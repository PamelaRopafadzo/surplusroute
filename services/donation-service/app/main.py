"""donation-service: surplus offers and safe claiming.

Run locally with:  uvicorn app.main:app --reload --port 8004
"""
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import cast

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app import consumer, models, outbox
from app.auth import CurrentUser, current_user, require_roles
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app.db import Base, SessionLocal, engine, get_db
from app.events import Publisher, RabbitPublisher, build_event
from app.matches import planned_units, visible_to_charity
from app.schemas import ClaimRequest, OfferCreate, OfferOut

_publisher: Publisher = RabbitPublisher()


def get_publisher() -> Publisher:
    return _publisher


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags("donation", "PathPrefix(`/api/offers`)"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    stops = []
    if settings.consume_events:
        stops = [consumer.start()[1], outbox.start_relay(SessionLocal, RabbitPublisher)[1]]
    registrar.start()
    yield
    registrar.stop()
    for stop in stops:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


@app.get("/health", tags=["health"])
def health(db: Session = Depends(get_db)) -> dict:
    """Also reports events waiting in the outbox: above 0 means RabbitMQ is not accepting them right now."""
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version,
            "outbox_waiting": outbox.pending(db)}


def _emit(db: Session, publisher: Publisher, routing_key: str, offer: models.Offer) -> None:
    """Store the event with the change (one commit), then try to publish it straight away."""
    outbox.add(db, routing_key, build_event(routing_key, _event_data(offer)))
    db.commit()
    outbox.relay(db, publisher)


def _out(o: models.Offer, planned: int | None = None) -> OfferOut:
    return OfferOut(**{f: getattr(o, f) for f in OfferOut.model_fields if f != "planned_units"},
                    planned_units=planned)


def _for_charity(db: Session, o: models.Offer, user: CurrentUser) -> OfferOut:
    if user.role != "charity_coordinator" or o.status != "AVAILABLE":
        return _out(o)
    return _out(o, planned_units(db, o.id, user.organisation_id))


def _event_data(o: models.Offer) -> dict:
    return {"offer_id": o.id, "organisation_id": o.organisation_id, "product_id": o.product_id,
            "product_name": o.product_name, "category": o.category, "quantity": o.quantity,
            "expiry_date": o.expiry_date.isoformat(), "pickup_lat": o.pickup_lat, "pickup_lon": o.pickup_lon,
            "status": o.status, "version": o.version, "claimed_by_org": o.claimed_by_org}


def _visible_offer(db: Session, offer_id: str, user: CurrentUser) -> models.Offer:
    """Stores see their own offers; charities see available offers matched to them and the ones they claimed."""
    offer = db.get(models.Offer, offer_id)
    if offer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    visible = (
        offer.organisation_id == user.organisation_id
        or (user.role == "charity_coordinator" and visible_to_charity(db, offer, user.organisation_id)))
    if not visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    return offer


@app.post("/offers", response_model=OfferOut, status_code=status.HTTP_201_CREATED, tags=["offers"])
def create_offer(body: OfferCreate, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(require_roles("manager")),
                 publisher: Publisher = Depends(get_publisher)) -> OfferOut:
    if body.expiry_date < date.today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Cannot offer food that has already expired")
    offer = models.Offer(organisation_id=user.organisation_id, created_by=user.id, **body.model_dump())
    db.add(offer)
    db.flush()                            # assigns the id and defaults used in the event
    _emit(db, publisher, "offer.created", offer)
    return _out(offer)


@app.get("/offers", response_model=list[OfferOut], tags=["offers"])
def list_offers(status_filter: str | None = Query(default=None, alias="status"),
                db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> list[OfferOut]:
    if user.role == "charity_coordinator":
        query = select(models.Offer).where(or_(models.Offer.status == "AVAILABLE",
                                               models.Offer.claimed_by_org == user.organisation_id))
    else:
        query = select(models.Offer).where(models.Offer.organisation_id == user.organisation_id)
    if status_filter:
        query = query.where(models.Offer.status == status_filter.upper())
    offers = list(db.scalars(query.order_by(models.Offer.expiry_date, models.Offer.created_at)))
    if user.role == "charity_coordinator":       # only offers matched to this charity (M4)
        offers = [o for o in offers if visible_to_charity(db, o, user.organisation_id)]
    return [_for_charity(db, o, user) for o in offers]


@app.get("/offers/{offer_id}", response_model=OfferOut, tags=["offers"])
def get_offer(offer_id: str, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)) -> OfferOut:
    return _for_charity(db, _visible_offer(db, offer_id, user), user)


@app.post("/offers/{offer_id}/claim", response_model=OfferOut, tags=["offers"])
def claim_offer(offer_id: str, body: ClaimRequest, db: Session = Depends(get_db),
                user: CurrentUser = Depends(require_roles("charity_coordinator")),
                publisher: Publisher = Depends(get_publisher)) -> OfferOut:
    """Optimistic locking (M2, algorithm 6.8).

    One atomic UPDATE succeeds only if the offer is still AVAILABLE and still
    has the version the charity saw. If two charities claim at the same time,
    the database lets exactly one of them change the row; the other updates
    0 rows and gets 409 Conflict. No lock is held while users are deciding.

    Since M5 a charity claims its planned share by default (never more than its
    free capacity for the day). If that is less than the whole offer, the
    offer is split: the claimed part becomes a new CLAIMED offer and the rest
    stays AVAILABLE for the other matched charities.
    """
    offer = db.get(models.Offer, offer_id)
    if offer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    if offer.status == "AVAILABLE" and not visible_to_charity(db, offer, user.organisation_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This offer was matched to other charities")
    if offer.version != body.version or offer.status != "AVAILABLE":
        # Checked first: if another charity claimed part of the offer, what this charity saw (and its
        # planned share) may no longer fit, and the honest answer is "it changed, reload it", not a size error.
        raise HTTPException(status.HTTP_409_CONFLICT, "This offer was already claimed or has changed; reload it")
    share = planned_units(db, offer_id, user.organisation_id)
    quantity = body.quantity or share or offer.quantity
    if quantity > offer.quantity:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Only {offer.quantity} units are offered")
    if share and quantity > share:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Matching planned {share} units for your charity (your free capacity today)")
    if quantity < offer.quantity:
        return _claim_part(db, publisher, offer, body.version, quantity, user)
    result = cast(CursorResult, db.execute(
        update(models.Offer)
        .where(models.Offer.id == offer_id, models.Offer.version == body.version,
               models.Offer.status == "AVAILABLE")
        .values(status="CLAIMED", claimed_by_org=user.organisation_id, claimed_by_user=user.id,
                claimed_at=datetime.now(timezone.utc), version=models.Offer.version + 1)
    ))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This offer was already claimed or has changed; reload it")
    db.refresh(offer)
    _emit(db, publisher, "offer.claimed", offer)
    return _out(offer)


def _claim_part(db: Session, publisher: Publisher, offer: models.Offer, version: int, quantity: int,
                user: CurrentUser) -> OfferOut:
    """Split the offer: the same optimistic lock reduces the original, and a new offer holds the claimed part."""
    result = cast(CursorResult, db.execute(
        update(models.Offer)
        .where(models.Offer.id == offer.id, models.Offer.version == version,
               models.Offer.status == "AVAILABLE", models.Offer.quantity > quantity)
        .values(quantity=models.Offer.quantity - quantity, version=models.Offer.version + 1)
    ))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This offer was already claimed or has changed; reload it")
    db.refresh(offer)
    part = models.Offer(organisation_id=offer.organisation_id, product_id=offer.product_id,
                        product_name=offer.product_name, category=offer.category, quantity=quantity,
                        expiry_date=offer.expiry_date, pickup_lat=offer.pickup_lat, pickup_lon=offer.pickup_lon,
                        notes=f"Part of offer {offer.id}", status="CLAIMED", created_by=offer.created_by,
                        claimed_by_org=user.organisation_id, claimed_by_user=user.id,
                        claimed_at=datetime.now(timezone.utc))
    db.add(part)
    db.flush()
    # Claimed part first: matching then already counts this charity's capacity as used when it
    # re-plans the rest. In the other order the rest was briefly planned back to the same charity,
    # and a second charity claiming in that moment was refused (found by an integration test, M6).
    outbox.add(db, "offer.claimed", build_event("offer.claimed", _event_data(part)))
    outbox.add(db, "offer.reduced", build_event("offer.reduced", _event_data(offer)))
    db.commit()
    outbox.relay(db, publisher)
    return _out(part)


@app.post("/offers/{offer_id}/complete", response_model=OfferOut, tags=["offers"])
def complete_offer(offer_id: str, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(current_user),
                   publisher: Publisher = Depends(get_publisher)) -> OfferOut:
    """Confirm pickup: by the charity that claimed it, or by the store's manager."""
    offer = _visible_offer(db, offer_id, user)
    allowed = (user.role == "charity_coordinator" and offer.claimed_by_org == user.organisation_id) or \
              (user.role == "manager" and offer.organisation_id == user.organisation_id)
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the claiming charity or the store manager can confirm pickup")
    if offer.status != "CLAIMED":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Offer is {offer.status}, not CLAIMED")
    offer.status, offer.completed_at, offer.version = "COMPLETED", datetime.now(timezone.utc), offer.version + 1
    _emit(db, publisher, "pickup.completed", offer)
    return _out(offer)


@app.post("/offers/{offer_id}/cancel", response_model=OfferOut, tags=["offers"])
def cancel_offer(offer_id: str, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(require_roles("manager")),
                 publisher: Publisher = Depends(get_publisher)) -> OfferOut:
    offer = _visible_offer(db, offer_id, user)
    if offer.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    if offer.status != "AVAILABLE":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Offer is {offer.status} and can no longer be cancelled")
    offer.status, offer.version = "CANCELLED", offer.version + 1
    _emit(db, publisher, "offer.cancelled", offer)
    return _out(offer)

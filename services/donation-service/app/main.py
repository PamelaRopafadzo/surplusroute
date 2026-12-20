"""donation-service: surplus offers and safe claiming.

Run locally with:  uvicorn app.main:app --reload --port 8004
"""
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import consumer, models
from app.auth import CurrentUser, current_user, require_roles
from app.config import settings
from app.db import Base, engine, get_db
from app.events import Publisher, RabbitPublisher, build_event, publish_safely
from app.matches import visible_to_charity
from app.schemas import ClaimRequest, OfferCreate, OfferOut

_publisher: Publisher = RabbitPublisher()


def get_publisher() -> Publisher:
    return _publisher


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    stop = None
    if settings.consume_events:
        _, stop = consumer.start()
    yield
    if stop:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}


def _out(o: models.Offer) -> OfferOut:
    return OfferOut(**{f: getattr(o, f) for f in OfferOut.model_fields})


def _event_data(o: models.Offer) -> dict:
    return {"offer_id": o.id, "organisation_id": o.organisation_id, "product_id": o.product_id,
            "product_name": o.product_name, "category": o.category, "quantity": o.quantity,
            "expiry_date": o.expiry_date.isoformat(), "pickup_lat": o.pickup_lat, "pickup_lon": o.pickup_lon,
            "status": o.status, "version": o.version, "claimed_by_org": o.claimed_by_org}


def _visible_offer(db: Session, offer_id: str, user: CurrentUser) -> models.Offer:
    """Stores see their own offers; charities see available offers matched to them and the ones they claimed."""
    offer = db.get(models.Offer, offer_id)
    visible = offer is not None and (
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
    db.commit()
    publish_safely(publisher, "offer.created", build_event("offer.created", _event_data(offer)))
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
    offers = db.scalars(query.order_by(models.Offer.expiry_date, models.Offer.created_at))
    if user.role == "charity_coordinator":       # only offers matched to this charity (M4)
        offers = [o for o in offers if visible_to_charity(db, o, user.organisation_id)]
    return [_out(o) for o in offers]


@app.get("/offers/{offer_id}", response_model=OfferOut, tags=["offers"])
def get_offer(offer_id: str, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)) -> OfferOut:
    return _out(_visible_offer(db, offer_id, user))


@app.post("/offers/{offer_id}/claim", response_model=OfferOut, tags=["offers"])
def claim_offer(offer_id: str, body: ClaimRequest, db: Session = Depends(get_db),
                user: CurrentUser = Depends(require_roles("charity_coordinator")),
                publisher: Publisher = Depends(get_publisher)) -> OfferOut:
    """Optimistic locking (M2, algorithm 6.8).

    One atomic UPDATE succeeds only if the offer is still AVAILABLE and still
    has the version the charity saw. If two charities claim at the same time,
    the database lets exactly one of them change the row; the other updates
    0 rows and gets 409 Conflict. No lock is held while users are deciding.
    """
    offer = db.get(models.Offer, offer_id)
    if offer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offer not found")
    if offer.status == "AVAILABLE" and not visible_to_charity(db, offer, user.organisation_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This offer was matched to other charities")
    result = db.execute(
        update(models.Offer)
        .where(models.Offer.id == offer_id, models.Offer.version == body.version,
               models.Offer.status == "AVAILABLE")
        .values(status="CLAIMED", claimed_by_org=user.organisation_id, claimed_by_user=user.id,
                claimed_at=datetime.now(timezone.utc), version=models.Offer.version + 1)
    )
    db.commit()
    if result.rowcount != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "This offer was already claimed or has changed; reload it")
    offer = db.get(models.Offer, offer_id)
    db.refresh(offer)
    publish_safely(publisher, "offer.claimed", build_event("offer.claimed", _event_data(offer)))
    return _out(offer)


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
    db.commit()
    publish_safely(publisher, "pickup.completed", build_event("pickup.completed", _event_data(offer)))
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
    db.commit()
    publish_safely(publisher, "offer.cancelled", build_event("offer.cancelled", _event_data(offer)))
    return _out(offer)

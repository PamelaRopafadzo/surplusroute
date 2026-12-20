"""inventory-service: products and the stock event log.

Run locally with:  uvicorn app.main:app --reload --port 8002
"""
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import consumer, models, outbox
from app.auth import CurrentUser, current_user, require_roles
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app.db import Base, SessionLocal, engine, get_db
from app.events import Publisher, RabbitPublisher, build_event, get_publisher
from app.schemas import ProductCreate, ProductOut, StockEventCreate, StockEventOut, StockOut
from app.stock import current_stock, maybe_snapshot

SIGN = {"STOCK_IN": 1, "SALE": -1, "WASTE": -1}


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags(
    "inventory", "PathPrefix(`/api/products`) || PathPrefix(`/api/stock-events`)"))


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


def _product_out(p: models.Product) -> ProductOut:
    return ProductOut(id=p.id, name=p.name, category=p.category, unit=p.unit, shelf_life_days=p.shelf_life_days)


def _event_out(e: models.StockEvent) -> StockEventOut:
    return StockEventOut(id=e.id, product_id=e.product_id, type=e.type, quantity=e.quantity,
                         expiry_date=e.expiry_date, recorded_at=e.recorded_at)


def _own_product(db: Session, product_id: str, user: CurrentUser) -> models.Product:
    """Return the product only if it belongs to the user's organisation (multi-tenancy)."""
    product = db.get(models.Product, product_id)
    if product is None or product.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@app.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED, tags=["products"])
def create_product(body: ProductCreate, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(require_roles("manager"))) -> ProductOut:
    product = models.Product(organisation_id=user.organisation_id, name=body.name,
                             category=body.category.value, unit=body.unit,
                             shelf_life_days=body.shelf_life_days)
    db.add(product)
    db.commit()
    return _product_out(product)


@app.get("/products", response_model=list[ProductOut], tags=["products"])
def list_products(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> list[ProductOut]:
    rows = db.scalars(select(models.Product).where(models.Product.organisation_id == user.organisation_id)
                      .order_by(models.Product.name))
    return [_product_out(p) for p in rows]


@app.post("/stock-events", response_model=StockEventOut, status_code=status.HTTP_201_CREATED, tags=["stock"])
def record_stock_event(body: StockEventCreate, db: Session = Depends(get_db),
                       user: CurrentUser = Depends(require_roles("manager", "staff")),
                       publisher: Publisher = Depends(get_publisher)) -> StockEventOut:
    product = _own_product(db, body.product_id, user)
    occurred_at = _check_occurred_at(body.occurred_at, user)
    if body.type.value == "STOCK_IN" and body.expiry_date is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "STOCK_IN needs an expiry_date")
    signed = SIGN[body.type.value] * body.quantity
    if signed < 0 and current_stock(db, product.id).stock + signed < 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not enough stock for this sale or waste")
    event = models.StockEvent(product_id=product.id, organisation_id=user.organisation_id,
                              type=body.type.value, quantity=signed,
                              expiry_date=body.expiry_date, recorded_by=user.id,
                              **({"recorded_at": occurred_at} if occurred_at else {}))
    db.add(event)
    db.flush()                            # the event is counted in current_stock below, same transaction
    outbox.add(db, "stock.updated", build_event("stock.updated", {
        "organisation_id": user.organisation_id,
        "product_id": product.id,
        "product_name": product.name,
        "category": product.category,
        "stock_event_id": event.id,
        "type": event.type,
        "quantity": event.quantity,
        "expiry_date": event.expiry_date.isoformat() if event.expiry_date else None,
        "current_stock": current_stock(db, product.id).stock,
    }, occurred_at=occurred_at))
    db.commit()                           # stock event and its announcement are stored together
    maybe_snapshot(db, product.id)
    outbox.relay(db, publisher)
    return _event_out(event)


MAX_BACKFILL = timedelta(days=90)


def _check_occurred_at(occurred_at: datetime | None, user: CurrentUser) -> datetime | None:
    """Past records may be imported by managers only, and only for the last 90 days."""
    if occurred_at is None:
        return None
    if user.role != "manager":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only managers can import past records")
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if occurred_at > now + timedelta(minutes=5):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "occurred_at cannot be in the future")
    if occurred_at < now - MAX_BACKFILL:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "occurred_at can be at most 90 days ago")
    return occurred_at


@app.get("/products/{product_id}/events", response_model=list[StockEventOut], tags=["stock"])
def list_events(product_id: str, db: Session = Depends(get_db),
                user: CurrentUser = Depends(current_user)) -> list[StockEventOut]:
    _own_product(db, product_id, user)
    rows = db.scalars(select(models.StockEvent).where(models.StockEvent.product_id == product_id)
                      .order_by(models.StockEvent.id))
    return [_event_out(e) for e in rows]


@app.get("/products/{product_id}/stock", response_model=StockOut, tags=["stock"])
def get_stock(product_id: str, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)) -> StockOut:
    _own_product(db, product_id, user)
    reading = current_stock(db, product_id)
    return StockOut(product_id=product_id, stock=reading.stock, events_replayed=reading.events_replayed,
                    snapshot_event_id=reading.snapshot_event_id)

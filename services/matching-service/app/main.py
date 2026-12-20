"""matching-service: charity profiles and matching offers to charities (M2 6.4 + 6.5).

Run locally with:  uvicorn app.main:app --reload --port 8006
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import consumer, models
from app.auth import CurrentUser, require_roles
from app.config import settings
from app.discovery import Registrar, traefik_tags
from app.db import Base, engine, get_db
from app.events import Publisher, RabbitPublisher, build_event, publish_safely
from app.matching import rematch
from app.schemas import CharityProfileIn, CharityProfileOut


# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags("matching", "PathPrefix(`/api/charities`)"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    stop = None
    if settings.consume_events:
        _thread, stop = consumer.start()
    registrar.start()
    yield
    registrar.stop()
    if stop:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)
_publisher: Publisher = RabbitPublisher()


def get_publisher() -> Publisher:
    return _publisher


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}


def _out(c: models.Charity) -> CharityProfileOut:
    return CharityProfileOut(organisation_id=c.organisation_id, name=c.name, lat=c.lat, lon=c.lon,
                             daily_capacity=c.daily_capacity, categories=c.categories.split(","))


@app.put("/charities/me", response_model=CharityProfileOut, tags=["charities"])
def save_my_profile(body: CharityProfileIn, db: Session = Depends(get_db),
                    user: CurrentUser = Depends(require_roles("charity_coordinator")),
                    publisher: Publisher = Depends(get_publisher)) -> CharityProfileOut:
    """Create or update the signed-in charity's location, capacity and accepted food.

    A new or moved charity can change the best plan, so open offers are re-matched.
    """
    charity = db.get(models.Charity, user.organisation_id) or models.Charity(organisation_id=user.organisation_id)
    charity.name, charity.lat, charity.lon = body.name, body.lat, body.lon
    charity.daily_capacity = body.daily_capacity
    charity.categories = ",".join(c.value for c in body.categories)
    db.add(charity)
    db.commit()
    publish_safely(publisher, "charity.updated", build_event("charity.updated", {
        "organisation_id": charity.organisation_id, "name": charity.name, "lat": charity.lat, "lon": charity.lon,
        "daily_capacity": charity.daily_capacity, "categories": charity.categories.split(",")}))
    rematch(db, publisher)
    return _out(charity)


@app.get("/charities/me", response_model=CharityProfileOut, tags=["charities"])
def my_profile(db: Session = Depends(get_db),
               user: CurrentUser = Depends(require_roles("charity_coordinator"))) -> CharityProfileOut:
    charity = db.get(models.Charity, user.organisation_id)
    if charity is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Set your location and capacity first")
    return _out(charity)


@app.get("/charities", response_model=list[CharityProfileOut], tags=["charities"])
def list_charities(db: Session = Depends(get_db),
                   _: CurrentUser = Depends(require_roles("admin"))) -> list[CharityProfileOut]:
    """All charity profiles, for the platform admin."""
    return [_out(c) for c in db.scalars(select(models.Charity).order_by(models.Charity.name))]

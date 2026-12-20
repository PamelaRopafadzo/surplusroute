"""matching-service: charity profiles now; nearby search and assignment in the next steps.

Run locally with:  uvicorn app.main:app --reload --port 8006
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.auth import CurrentUser, require_roles
from app.config import settings
from app.db import Base, engine, get_db
from app.schemas import CharityProfileIn, CharityProfileOut


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}


def _out(c: models.Charity) -> CharityProfileOut:
    return CharityProfileOut(organisation_id=c.organisation_id, name=c.name, lat=c.lat, lon=c.lon,
                             daily_capacity=c.daily_capacity, categories=c.categories.split(","))


@app.put("/charities/me", response_model=CharityProfileOut, tags=["charities"])
def save_my_profile(body: CharityProfileIn, db: Session = Depends(get_db),
                    user: CurrentUser = Depends(require_roles("charity_coordinator"))) -> CharityProfileOut:
    """Create or update the signed-in charity's location, capacity and accepted food."""
    charity = db.get(models.Charity, user.organisation_id) or models.Charity(organisation_id=user.organisation_id)
    charity.name, charity.lat, charity.lon = body.name, body.lat, body.lon
    charity.daily_capacity = body.daily_capacity
    charity.categories = ",".join(c.value for c in body.categories)
    db.add(charity)
    db.commit()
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

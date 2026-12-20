"""Database tables owned by routing-service."""
from datetime import date

from sqlalchemy import Date, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CharityLocation(Base):
    """Where each charity starts and ends its pickups (from charity.updated)."""
    __tablename__ = "charity_locations"

    charity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)


class Pickup(Base):
    """A claimed offer waiting to be collected (from offer.claimed until pickup.completed)."""
    __tablename__ = "pickups"

    offer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    charity_id: Mapped[str] = mapped_column(String(36), index=True)
    product_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    expiry_date: Mapped[date] = mapped_column(Date)


class PlannedRoute(Base):
    __tablename__ = "planned_routes"

    charity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    route_json: Mapped[str] = mapped_column(Text)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)

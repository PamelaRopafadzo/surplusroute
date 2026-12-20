"""Database tables owned by matching-service."""
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Charity(Base):
    """What matching needs to know about a charity: where it is, how much it can take, what it accepts."""
    __tablename__ = "charities"

    organisation_id: Mapped[str] = mapped_column(String(36), primary_key=True)   # from the JWT
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    daily_capacity: Mapped[int] = mapped_column(Integer)          # units of food it can take per day
    categories: Mapped[str] = mapped_column(String(200))          # comma-separated, e.g. "bakery,produce"
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc))


class OpenOffer(Base):
    """An offer that is still available, copied from donation-service's offer.created event."""
    __tablename__ = "open_offers"

    offer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organisation_id: Mapped[str] = mapped_column(String(36))          # the store
    product_id: Mapped[str] = mapped_column(String(36))
    product_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(50))
    quantity: Mapped[int] = mapped_column(Integer)
    expiry_date: Mapped[date] = mapped_column(Date)
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    matched_to: Mapped[str | None] = mapped_column(String(2000), nullable=True)   # last published plan


class ClaimedUnits(Base):
    """Units a charity has already claimed on a day, subtracted from its daily capacity."""
    __tablename__ = "claimed_units"

    charity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    units: Mapped[int] = mapped_column(Integer, default=0)


class ProcessedEvent(Base):
    """Event ids already handled, so a redelivered event has no effect (idempotent consumer)."""
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)

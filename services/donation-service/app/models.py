"""Database tables owned by donation-service."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Offer(Base):
    """A batch of surplus food offered by a store.

    Lifecycle: AVAILABLE -> CLAIMED -> COMPLETED, or AVAILABLE -> CANCELLED.
    `version` increases on every change and is used for optimistic locking.
    """

    __tablename__ = "offers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    organisation_id: Mapped[str] = mapped_column(String(36), index=True)       # the store
    product_id: Mapped[str] = mapped_column(String(36))
    product_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(50))
    quantity: Mapped[int] = mapped_column(Integer)
    expiry_date: Mapped[date] = mapped_column(Date)
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(36))
    claimed_by_org: Mapped[str | None] = mapped_column(String(36), nullable=True)
    claimed_by_user: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OfferMatch(Base):
    """Which charities matching-service chose for an offer (from offer.matched).

    No row yet, or an empty list, means the offer is visible to every charity:
    food is never hidden just because matching is slow, down or found nobody.
    """
    __tablename__ = "offer_matches"

    offer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    charity_ids: Mapped[str] = mapped_column(String(2000), default="")    # comma-separated
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class PlannedShare(Base):
    """How many units matching-service planned for each charity (from offer.matched, M5).

    A charity's claim is limited to its planned share, which never exceeds its
    free capacity for the day. A charity shown an offer with 0 planned units
    (its capacity is used up, but nobody else can take this food) may still
    claim it, so that food is not wasted.
    """
    __tablename__ = "planned_shares"

    offer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    charity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    units: Mapped[int] = mapped_column(Integer, default=0)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)

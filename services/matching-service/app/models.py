"""Database tables owned by matching-service."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String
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

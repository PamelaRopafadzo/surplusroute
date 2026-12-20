"""Request and response shapes. Pydantic rejects invalid input with HTTP 422."""
from datetime import date, datetime

from pydantic import BaseModel, Field


class OfferCreate(BaseModel):
    product_id: str
    product_name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    quantity: int = Field(gt=0, le=100_000)
    expiry_date: date
    pickup_lat: float | None = Field(default=None, ge=-90, le=90)
    pickup_lon: float | None = Field(default=None, ge=-180, le=180)
    notes: str | None = Field(default=None, max_length=500)


class ClaimRequest(BaseModel):
    version: int = Field(ge=1, description="The version the charity saw; the claim fails if it changed")
    quantity: int | None = Field(default=None, gt=0, description=(
        "Units to claim. Default: the charity's planned share, or the whole offer if none was planned. "
        "Claiming less than the whole offer splits it; the rest stays available."))


class OfferOut(BaseModel):
    id: str
    organisation_id: str
    product_id: str
    product_name: str
    category: str
    quantity: int
    expiry_date: date
    pickup_lat: float | None
    pickup_lon: float | None
    notes: str | None
    status: str
    version: int
    claimed_by_org: str | None
    created_at: datetime
    claimed_at: datetime | None
    completed_at: datetime | None
    planned_units: int | None = Field(default=None, description="Charities only: units matching planned for you")

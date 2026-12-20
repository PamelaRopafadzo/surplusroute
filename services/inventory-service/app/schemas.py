"""Request and response shapes. Pydantic rejects invalid input with HTTP 422."""
from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class Category(str, Enum):
    bakery = "bakery"
    dairy = "dairy"
    produce = "produce"
    prepared_meals = "prepared_meals"
    meat_fish = "meat_fish"
    other = "other"


class EventType(str, Enum):
    STOCK_IN = "STOCK_IN"
    SALE = "SALE"
    WASTE = "WASTE"


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: Category
    unit: str = Field(default="item", max_length=20)
    shelf_life_days: int = Field(gt=0, le=365)


class ProductOut(BaseModel):
    id: str
    name: str
    category: str
    unit: str
    shelf_life_days: int


class StockEventCreate(BaseModel):
    product_id: str
    type: EventType
    quantity: int = Field(gt=0, le=100_000, description="Always positive; the type decides the sign")
    expiry_date: date | None = None
    occurred_at: datetime | None = Field(
        default=None,
        description="When it happened, for importing past records (e.g. from a till system). "
                    "Managers only, at most 90 days back, never in the future. Default: now.")


class StockEventOut(BaseModel):
    id: int
    product_id: str
    type: str
    quantity: int
    expiry_date: date | None
    recorded_at: datetime


class StockOut(BaseModel):
    product_id: str
    stock: int
    events_replayed: int = Field(description="Events read after the last snapshot")
    snapshot_event_id: int = Field(description="0 when no snapshot exists yet")

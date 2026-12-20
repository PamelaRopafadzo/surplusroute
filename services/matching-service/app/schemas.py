"""Request and response shapes. Pydantic rejects invalid input with HTTP 422."""
from enum import Enum

from pydantic import BaseModel, Field, field_validator

# The k-d tree projects coordinates onto a flat grid around Warsaw (M2, 6.4),
# so charities must be in the Warsaw area for distances to be accurate.
WARSAW_LAT = (51.95, 52.55)
WARSAW_LON = (20.60, 21.45)


class Category(str, Enum):
    bakery = "bakery"
    dairy = "dairy"
    produce = "produce"
    prepared_meals = "prepared_meals"
    meat_fish = "meat_fish"
    other = "other"


class CharityProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=WARSAW_LAT[0], le=WARSAW_LAT[1], description="Must be in the Warsaw area")
    lon: float = Field(ge=WARSAW_LON[0], le=WARSAW_LON[1], description="Must be in the Warsaw area")
    daily_capacity: int = Field(gt=0, le=10_000, description="Units of food the charity can take per day")
    categories: list[Category] = Field(min_length=1, description="Food categories the charity accepts")

    @field_validator("categories")
    @classmethod
    def no_duplicates(cls, value: list[Category]) -> list[Category]:
        return sorted(set(value), key=lambda c: c.value)


class CharityProfileOut(BaseModel):
    organisation_id: str
    name: str
    lat: float
    lon: float
    daily_capacity: int
    categories: list[str]

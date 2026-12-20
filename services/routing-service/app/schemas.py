"""Request and response shapes."""
from pydantic import BaseModel, Field


class Point(BaseModel):
    lat: float = Field(ge=51.95, le=52.55, description="Warsaw area")
    lon: float = Field(ge=20.60, le=21.45, description="Warsaw area")


class TravelTimeRequest(BaseModel):
    points: list[Point] = Field(min_length=2, max_length=25)


class TravelTimeResponse(BaseModel):
    minutes: list[list[float]]
    mode: str
    cached: bool

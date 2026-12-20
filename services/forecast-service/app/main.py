"""forecast-service: sales forecasts (and, from step 9, surplus risk scores).

Run locally with:  uvicorn app.main:app --reload --port 8003
"""
from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.config import settings
from app.forecasting import forecast_sales

app = FastAPI(title=settings.service_name, version=settings.service_version)


class ForecastRequest(BaseModel):
    daily_sales: list[float] = Field(min_length=1, max_length=3650, description="Oldest day first")
    horizon: int = Field(default=3, ge=1, le=30)


class ForecastResponse(BaseModel):
    method: str
    forecast: list[float]
    alpha: float | None = None
    beta: float | None = None
    gamma: float | None = None
    validation_mae: float | None = None
    baseline_mae: float | None = None


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok", "service": settings.service_name, "version": settings.service_version}


@app.post("/forecasts/preview", response_model=ForecastResponse, tags=["forecast"])
def preview_forecast(body: ForecastRequest) -> ForecastResponse:
    """Forecast from a list of daily sales. Lets you try the algorithm directly in /docs."""
    result = forecast_sales(body.daily_sales, body.horizon)
    return ForecastResponse(**result.__dict__)

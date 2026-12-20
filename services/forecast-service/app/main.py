"""forecast-service: sales forecasts and surplus risk scores.

Run locally with:  uvicorn app.main:app --reload --port 8003
"""
from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.config import settings
from app.forecasting import forecast_sales
from app.risk import expected_demand, is_alert, risk_score, top_k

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


class ProductRiskInput(BaseModel):
    product_id: str
    name: str
    stock: int = Field(ge=0)
    days_until_expiry: int = Field(ge=0, le=365)
    daily_sales: list[float] = Field(min_length=1, max_length=3650, description="Oldest day first")


class RiskRequest(BaseModel):
    products: list[ProductRiskInput] = Field(min_length=1, max_length=10_000)
    top: int = Field(default=10, ge=1, le=100)


class RiskItem(BaseModel):
    product_id: str
    name: str
    stock: int
    expected_demand: float
    expected_surplus: float
    score: float
    alert: bool


@app.post("/risk/preview", response_model=list[RiskItem], tags=["risk"])
def preview_risk(body: RiskRequest) -> list[RiskItem]:
    """Forecast each product, score its surplus risk and return the top-k riskiest."""
    scores = []
    for p in body.products:
        horizon = max(1, p.days_until_expiry)
        forecast = forecast_sales(p.daily_sales, horizon).forecast
        scores.append(risk_score(p.product_id, p.name, p.stock, expected_demand(forecast, p.days_until_expiry)))
    return [RiskItem(**item.__dict__, alert=is_alert(item, settings.alert_threshold))
            for item in top_k(scores, body.top)]

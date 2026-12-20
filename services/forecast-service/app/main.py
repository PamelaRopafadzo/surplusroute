"""forecast-service: sales forecasts and surplus risk scores.

Run locally with:  uvicorn app.main:app --reload --port 8003
"""
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import consumer, models
from app.auth import CurrentUser, current_user
from app.config import settings
from app.trends import product_trends
from app.discovery import Registrar, traefik_tags
from app.db import Base, engine, get_db
from app.forecasting import forecast_sales
from app.risk import expected_demand, is_alert, risk_score, top_k

# Gateway routes, published in Consul for Traefik (M6)
registrar = Registrar(settings.service_name, traefik_tags(
    "forecast", "PathPrefix(`/api/alerts`) || PathPrefix(`/api/forecasts`)"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    stop = None
    if settings.consume_events:
        _thread, stop = consumer.start()
    registrar.start()
    yield
    registrar.stop()
    if stop:
        stop.set()


app = FastAPI(title=settings.service_name, version=settings.service_version, lifespan=lifespan)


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


class AlertOut(BaseModel):
    product_id: str
    name: str
    stock: int
    expected_demand: float
    expected_surplus: float
    score: float
    days_until_expiry: int
    forecast_method: str
    alert: bool


@app.get("/alerts", response_model=list[AlertOut], tags=["risk"])
def list_alerts(top: int = Query(default=10, ge=1, le=100), only_alerts: bool = True,
                db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> list[AlertOut]:
    """The riskiest products of the user's own organisation, highest score first."""
    query = select(models.RiskRecord).where(models.RiskRecord.organisation_id == user.organisation_id)
    if only_alerts:
        query = query.where(models.RiskRecord.alert.is_(True))
    rows = db.scalars(query.order_by(models.RiskRecord.score.desc(), models.RiskRecord.product_id).limit(top))
    return [AlertOut(product_id=r.product_id, name=r.name, stock=r.stock, expected_demand=r.expected_demand,
                     expected_surplus=r.expected_surplus, score=r.score, days_until_expiry=r.days_until_expiry,
                     forecast_method=r.forecast_method, alert=r.alert) for r in rows]


@app.get("/forecasts", tags=["risk"])
def list_forecasts(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> list[dict]:
    """For the store dashboard's charts (F4): every product of the user's own organisation with its last
    28 days of sales, the forecast for the next 3 days and the change against the week before."""
    return [t.__dict__ for t in product_trends(db, user.organisation_id, date.today())]

"""Sales history, forecast and trend per product, for the store dashboard's charts (F4, M6)."""
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.forecasting import forecast_sales
from app.pipeline import sales_history

CHART_DAYS = 28           # days of history shown on the chart
HORIZON = 3               # days of forecast shown after it


@dataclass
class ProductTrend:
    product_id: str
    name: str
    stock: int
    method: str
    history: list[dict] = field(default_factory=list)     # [{"day": "2026-12-01", "units": 12}, ...]
    forecast: list[dict] = field(default_factory=list)
    last_7_days: float = 0
    previous_7_days: float = 0
    trend_pct: float | None = None                       # change of the last week against the week before
    alert: bool = False
    score: float | None = None


def week_on_week(history: list[float]) -> tuple[float, float, float | None]:
    """Units sold in the last 7 days, the 7 before, and the change in % (None without a full previous week
    or when nothing was sold in it)."""
    last, previous = sum(history[-7:]), sum(history[-14:-7])
    if len(history) < 14 or previous == 0:
        return last, previous, None
    return last, previous, round(100 * (last - previous) / previous, 1)


def product_trends(db: Session, organisation_id: str, today: date) -> list[ProductTrend]:
    products = db.scalars(select(models.ProductState).where(models.ProductState.organisation_id == organisation_id)
                          .order_by(models.ProductState.name)).all()
    risks = {r.product_id: r for r in db.scalars(
        select(models.RiskRecord).where(models.RiskRecord.organisation_id == organisation_id))}
    result = []
    for p in products:
        history = sales_history(db, p.product_id, today)
        forecast = forecast_sales(history, HORIZON)
        shown = history[-CHART_DAYS:]
        start = today - timedelta(days=len(shown))
        last, previous, pct = week_on_week(history)
        risk = risks.get(p.product_id)
        result.append(ProductTrend(
            product_id=p.product_id, name=p.name, stock=p.current_stock, method=forecast.method,
            history=[{"day": (start + timedelta(days=i)).isoformat(), "units": units} for i, units in enumerate(shown)],
            forecast=[{"day": (today + timedelta(days=i)).isoformat(), "units": round(max(0.0, units), 1)}
                      for i, units in enumerate(forecast.forecast)],
            last_7_days=last, previous_7_days=previous, trend_pct=pct,
            alert=bool(risk and risk.alert), score=risk.score if risk else None))
    return result

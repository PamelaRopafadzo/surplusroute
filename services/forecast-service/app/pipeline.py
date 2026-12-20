"""stock.updated  ->  update sales history  ->  forecast  ->  risk score  ->  surplus.detected

This is the first end-to-end slice of SurplusRoute (M3). It reuses the
algorithms from steps 8 and 9 (Holt-Winters forecasting and the risk score).
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.events import Publisher, build_event, publish_safely
from app.forecasting import forecast_sales
from app.risk import expected_demand, is_alert, risk_score


def sales_history(db: Session, product_id: str, today: date) -> list[float]:
    """Daily units sold up to yesterday, oldest first; days without sales count as 0."""
    start = today - timedelta(days=settings.history_days)
    rows = db.scalars(select(models.DailySales).where(models.DailySales.product_id == product_id,
                                                      models.DailySales.day >= start,
                                                      models.DailySales.day < today)
                      .order_by(models.DailySales.day)).all()
    if not rows:
        return []
    by_day = {r.day: r.units for r in rows}
    first = rows[0].day
    return [float(by_day.get(first + timedelta(days=i), 0)) for i in range((today - first).days)]


def recalculate(db: Session, product: models.ProductState, today: date) -> models.RiskRecord:
    days_left = max(0, (product.expiry_date - today).days + 1) if product.expiry_date else 0
    history = sales_history(db, product.product_id, today)
    forecast = forecast_sales(history, max(1, days_left))
    score = risk_score(product.product_id, product.name, product.current_stock,
                       expected_demand(forecast.forecast, days_left))
    record = db.get(models.RiskRecord, product.product_id) or models.RiskRecord(product_id=product.product_id)
    record.organisation_id, record.name, record.stock = product.organisation_id, product.name, score.stock
    record.expected_demand, record.expected_surplus, record.score = (score.expected_demand,
                                                                     score.expected_surplus, score.score)
    record.forecast_method, record.days_until_expiry = forecast.method, days_left
    # No alert without evidence: a product needs sales history and a known expiry date
    # before its risk can be judged (otherwise every new product would look 100% at risk).
    record.alert = bool(history) and product.expiry_date is not None and is_alert(score, settings.alert_threshold)
    db.add(record)
    return record


def handle_stock_updated(db: Session, event: dict, publisher: Publisher, today: date | None = None) -> str:
    """Process one stock.updated event. Returns what happened, for logging and tests."""
    if db.get(models.ProcessedEvent, event["event_id"]):
        return "duplicate"
    data = event["data"]
    today = today or datetime.fromisoformat(event["occurred_at"]).date()

    product = db.get(models.ProductState, data["product_id"])
    if product is None:
        product = models.ProductState(product_id=data["product_id"], organisation_id=data["organisation_id"],
                                      name=data["product_name"], category=data["category"])
        db.add(product)
    product.current_stock = data["current_stock"]
    if data["type"] == "STOCK_IN" and data.get("expiry_date"):
        product.expiry_date = date.fromisoformat(data["expiry_date"])
    if data["type"] == "SALE":
        day = db.get(models.DailySales, (product.product_id, today))
        if day is None:
            day = models.DailySales(product_id=product.product_id, day=today, units=0)
            db.add(day)
        day.units += -data["quantity"]   # sales arrive as negative quantities
    db.flush()

    was_alert = bool(getattr(db.get(models.RiskRecord, product.product_id), "alert", False))
    record = recalculate(db, product, today)
    db.add(models.ProcessedEvent(event_id=event["event_id"]))
    db.commit()

    # Every recalculation, so the store's dashboard can refresh its numbers live (M6). Without it the
    # dashboard only heard about alerts turning on or off, and reloaded too early after a pickup.
    publish_safely(publisher, "risk.updated", build_event("risk.updated", {
        "organisation_id": record.organisation_id, "product_id": record.product_id,
        "stock": record.stock, "risk_score": record.score, "alert": record.alert,
    }))

    if record.alert and not was_alert:   # announce only when a product becomes at risk
        publish_safely(publisher, "surplus.detected", build_event("surplus.detected", {
            "organisation_id": record.organisation_id,
            "product_id": record.product_id,
            "product_name": record.name,
            "category": product.category,
            "stock": record.stock,
            "expected_demand": record.expected_demand,
            "expected_surplus": record.expected_surplus,
            "risk_score": record.score,
            "expiry_date": product.expiry_date.isoformat() if product.expiry_date else None,
        }))
        return "alert"
    if was_alert and not record.alert:   # e.g. the surplus was donated: tell the store the alert is gone
        publish_safely(publisher, "surplus.cleared", build_event("surplus.cleared", {
            "organisation_id": record.organisation_id, "product_id": record.product_id,
            "product_name": record.name, "stock": record.stock, "risk_score": record.score,
        }))
        return "cleared"
    return "updated"

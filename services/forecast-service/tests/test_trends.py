"""Data for the dashboard charts (F4, M6): history, forecast and week-on-week trend per product."""
from datetime import date, timedelta

from app import models
from app.trends import product_trends, week_on_week
from tests.conftest import make_token


def _product(db, product="bread", org="org-bakery", per_day=lambda i: 10, days=21, today=None):
    today = today or date.today()
    db.add(models.ProductState(product_id=product, organisation_id=org, name=product.title(), category="bakery",
                               current_stock=40, expiry_date=today + timedelta(days=1)))
    for i in range(days):
        db.add(models.DailySales(product_id=product, day=today - timedelta(days=days - i), units=per_day(i)))
    db.commit()


def test_week_on_week_change():
    assert week_on_week([10] * 7 + [12] * 7) == (84, 70, 20.0)
    assert week_on_week([5] * 10) == (35, 15, None)             # no full previous week
    assert week_on_week([0] * 7 + [3] * 7) == (21, 0, None)     # nothing sold the week before


def test_history_forecast_and_trend(db):
    today = date(2026, 12, 20)
    _product(db, per_day=lambda i: 10 if i < 14 else 15, days=35, today=today)
    [trend] = product_trends(db, "org-bakery", today)
    assert len(trend.history) == 28                              # the chart shows four weeks
    assert trend.history[-1] == {"day": "2026-12-19", "units": 15.0}
    assert [f["day"] for f in trend.forecast] == ["2026-12-20", "2026-12-21", "2026-12-22"]
    assert all(f["units"] >= 0 for f in trend.forecast)
    assert trend.last_7_days == 105 and trend.trend_pct == 0.0 and trend.stock == 40


def test_endpoint_returns_only_own_products(client, session_factory):
    db = session_factory()
    _product(db, "bread", "org-bakery")
    _product(db, "milk", "org-other")
    db.close()
    body = client.get("/forecasts", headers=make_token(org="org-bakery")).json()
    assert [p["product_id"] for p in body] == ["bread"]
    assert body[0]["history"] and body[0]["forecast"] and body[0]["method"]
    assert client.get("/forecasts").status_code == 401

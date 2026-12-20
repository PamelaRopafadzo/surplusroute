"""End-to-end slice: stock.updated -> forecast -> risk -> surplus.detected (M3 step 10)."""
import uuid
from datetime import date, timedelta

from app import models
from app.pipeline import handle_stock_updated, sales_history
from tests.conftest import make_token

TODAY = date(2026, 12, 20)


def stock_event(type_, quantity, current_stock, product="bread", org="org-bakery",
                expiry=None, day=TODAY, event_id=None):
    return {
        "event_id": event_id or str(uuid.uuid4()),
        "event_type": "stock.updated",
        "occurred_at": f"{day.isoformat()}T10:00:00+00:00",
        "data": {"organisation_id": org, "product_id": product, "product_name": product.title(),
                 "category": "bakery", "stock_event_id": 1, "type": type_, "quantity": quantity,
                 "expiry_date": expiry.isoformat() if expiry else None, "current_stock": current_stock},
    }


def seed_sales(db, publisher, product, per_day, days):
    """Sales history before TODAY, recorded through the pipeline itself; stock sells out exactly."""
    stock = per_day * days
    handle_stock_updated(db, stock_event("STOCK_IN", stock, stock, product=product,
                                         expiry=TODAY + timedelta(days=60), day=TODAY - timedelta(days=days)),
                         publisher)
    for d in range(days, 0, -1):
        stock -= per_day
        handle_stock_updated(db, stock_event("SALE", -per_day, stock, product=product,
                                             day=TODAY - timedelta(days=d)), publisher)
    return stock


def test_sales_history_fills_missing_days_with_zero(db, publisher):
    handle_stock_updated(db, stock_event("SALE", -4, 10, day=TODAY - timedelta(days=3)), publisher)
    handle_stock_updated(db, stock_event("SALE", -2, 8, day=TODAY - timedelta(days=1)), publisher)
    assert sales_history(db, "bread", TODAY) == [4.0, 0.0, 2.0]


def test_slow_seller_with_close_expiry_raises_surplus_detected(db, publisher):
    stock = seed_sales(db, publisher, "bread", per_day=5, days=14)
    publisher.sent.clear()
    # 60 fresh loaves expiring in 2 days, but only about 5 sell per day
    result = handle_stock_updated(db, stock_event("STOCK_IN", 60, stock + 60,
                                                  expiry=TODAY + timedelta(days=1)), publisher)
    assert result == "alert"
    assert [k for k, _ in publisher.sent] == ["risk.updated", "surplus.detected"]
    routing_key, payload = publisher.sent[1]
    assert payload["data"]["product_id"] == "bread"
    assert payload["data"]["risk_score"] >= 0.3


def test_fast_seller_raises_no_alert(db, publisher):
    seed_sales(db, publisher, "milk", per_day=30, days=14)
    publisher.sent.clear()
    result = handle_stock_updated(db, stock_event("STOCK_IN", 40, 40, product="milk",
                                                  expiry=TODAY + timedelta(days=3)), publisher)
    assert result == "updated"
    assert [k for k, _ in publisher.sent] == ["risk.updated"]      # numbers changed, no alert


def test_alert_is_published_only_once(db, publisher):
    stock = seed_sales(db, publisher, "bread", per_day=5, days=14)
    publisher.sent.clear()
    handle_stock_updated(db, stock_event("STOCK_IN", 60, stock + 60, expiry=TODAY + timedelta(days=1)), publisher)
    handle_stock_updated(db, stock_event("SALE", -1, stock + 59), publisher)
    assert len([k for k, _ in publisher.sent if k == "surplus.detected"]) == 1


def test_duplicate_event_is_ignored(db, publisher):
    event = stock_event("SALE", -3, 7, event_id="same-id")
    assert handle_stock_updated(db, event, publisher) == "updated"
    assert handle_stock_updated(db, event, publisher) == "duplicate"
    assert db.get(models.DailySales, ("bread", TODAY)).units == 3


def test_alerts_endpoint_shows_only_own_organisation(client, session_factory, publisher):
    db = session_factory()
    stock = seed_sales(db, publisher, "bread", per_day=5, days=14)
    handle_stock_updated(db, stock_event("STOCK_IN", 60, stock + 60, expiry=TODAY + timedelta(days=1)), publisher)
    db.close()
    own = client.get("/alerts", headers=make_token(org="org-bakery")).json()
    other = client.get("/alerts", headers=make_token(org="org-other")).json()
    assert [a["product_id"] for a in own] == ["bread"]
    assert own[0]["alert"] is True
    assert other == []


def test_alerts_endpoint_requires_login(client):
    assert client.get("/alerts").status_code == 401


def test_new_product_without_history_is_not_flagged(db, publisher):
    result = handle_stock_updated(db, stock_event("STOCK_IN", 50, 50, product="cake",
                                                  expiry=TODAY + timedelta(days=1)), publisher)
    assert result == "updated"
    assert [k for k, _ in publisher.sent] == ["risk.updated"]


def test_donating_the_surplus_clears_the_alert(db, publisher):
    stock = seed_sales(db, publisher, "bread", per_day=5, days=14)
    handle_stock_updated(db, stock_event("STOCK_IN", 60, stock + 60, expiry=TODAY + timedelta(days=1)), publisher)
    publisher.sent.clear()
    # a charity collected 52 loaves (M4: inventory-service records them as a DONATION)
    result = handle_stock_updated(db, stock_event("DONATION", -52, stock + 8), publisher)
    assert result == "cleared"
    routing_key, payload = publisher.sent[1]
    assert routing_key == "surplus.cleared" and payload["data"]["product_id"] == "bread"


def test_every_recalculation_announces_the_new_risk(db, publisher):
    """risk.updated (M6) lets the store dashboard refresh live, even when no alert turns on or off."""
    stock = seed_sales(db, publisher, "bread", per_day=5, days=14)
    handle_stock_updated(db, stock_event("STOCK_IN", 60, stock + 60, expiry=TODAY + timedelta(days=1)), publisher)
    publisher.sent.clear()
    handle_stock_updated(db, stock_event("DONATION", -10, stock + 50), publisher)    # still at risk
    [(key, payload)] = publisher.sent
    assert key == "risk.updated"
    assert payload["data"]["organisation_id"] == "org-bakery" and payload["data"]["stock"] == stock + 50
    assert payload["data"]["alert"] is True

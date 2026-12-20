"""Importing past records with occurred_at (used for till history and demo data)."""
from datetime import datetime, timedelta, timezone

from tests.test_products_and_events import MANAGER, STAFF, create_bread


def _post(client, product_id, type_, qty, when, headers=MANAGER, expiry="2027-01-10"):
    body = {"product_id": product_id, "type": type_, "quantity": qty, "occurred_at": when.isoformat()}
    if type_ == "STOCK_IN":
        body["expiry_date"] = expiry
    return client.post("/stock-events", json=body, headers=headers)


def test_manager_imports_past_sale_and_event_keeps_its_date(client, publisher):
    product_id = create_bread(client)
    ten_days_ago = datetime.now(timezone.utc) - timedelta(days=10)
    assert _post(client, product_id, "STOCK_IN", 20, ten_days_ago).status_code == 201
    response = _post(client, product_id, "SALE", 5, ten_days_ago + timedelta(hours=2))
    assert response.status_code == 201
    assert response.json()["recorded_at"].startswith((ten_days_ago + timedelta(hours=2)).date().isoformat())
    occurred = datetime.fromisoformat(publisher.sent[-1][1]["occurred_at"])
    assert abs(occurred - (ten_days_ago + timedelta(hours=2))) < timedelta(seconds=1)
    assert publisher.sent[-1][1]["data"]["current_stock"] == 15


def test_future_date_is_rejected(client, publisher):
    product_id = create_bread(client)
    tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
    assert _post(client, product_id, "STOCK_IN", 5, tomorrow).status_code == 422
    assert publisher.sent == []


def test_more_than_90_days_back_is_rejected(client):
    product_id = create_bread(client)
    old = datetime.now(timezone.utc) - timedelta(days=91)
    assert _post(client, product_id, "STOCK_IN", 5, old).status_code == 422


def test_staff_cannot_import_past_records(client):
    product_id = create_bread(client)
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    assert _post(client, product_id, "STOCK_IN", 5, yesterday, headers=STAFF).status_code == 403


def test_without_occurred_at_the_time_is_now(client, publisher):
    product_id = create_bread(client)
    client.post("/stock-events", headers=MANAGER, json={
        "product_id": product_id, "type": "STOCK_IN", "quantity": 5, "expiry_date": "2027-01-10"})
    occurred = datetime.fromisoformat(publisher.sent[-1][1]["occurred_at"])
    assert datetime.now(timezone.utc) - occurred < timedelta(seconds=10)

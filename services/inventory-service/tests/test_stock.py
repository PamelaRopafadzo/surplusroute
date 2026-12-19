"""Tests for current stock from the event log (M2, algorithm 6.3)."""
import random

from app import stock as stock_module
from app.stock import replay
from tests.conftest import make_token
from tests.test_products_and_events import MANAGER, create_bread, event


def test_replay_matches_m2_worked_example():
    # From M2 section 6.3: Bread +50, -8, +20, -2 and Milk +40, -5, -3
    assert replay([50, -8, 20, -2]) == 60
    assert replay([40, -5, -3]) == 32


def test_replay_from_snapshot_equals_full_replay():
    random.seed(7)
    events = [random.choice([1, -1]) * random.randint(1, 20) for _ in range(500)]
    snapshot_total = replay(events[:300])
    assert replay(events[300:], start=snapshot_total) == replay(events)


def test_stock_endpoint(client):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 50)
    event(client, product_id, "SALE", 8, expiry=None)
    event(client, product_id, "STOCK_IN", 20)
    event(client, product_id, "WASTE", 2, expiry=None)
    body = client.get(f"/products/{product_id}/stock", headers=MANAGER).json()
    assert body["stock"] == 60
    assert body["events_replayed"] == 4


def test_new_product_has_zero_stock(client):
    product_id = create_bread(client)
    assert client.get(f"/products/{product_id}/stock", headers=MANAGER).json()["stock"] == 0


def test_cannot_sell_more_than_in_stock(client):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 5)
    assert event(client, product_id, "SALE", 6, expiry=None).status_code == 409
    assert event(client, product_id, "SALE", 5, expiry=None).status_code == 201


def test_snapshot_limits_replay_and_keeps_total_correct(client, monkeypatch):
    monkeypatch.setattr(stock_module, "SNAPSHOT_EVERY", 10)
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 100)
    for _ in range(24):
        event(client, product_id, "SALE", 1, expiry=None)
    # 25 events in total: snapshots after 10 and 20, so only 5 are replayed
    body = client.get(f"/products/{product_id}/stock", headers=MANAGER).json()
    assert body["stock"] == 100 - 24
    assert body["snapshot_event_id"] > 0
    assert body["events_replayed"] == 5


def test_stock_of_another_shops_product_is_hidden(client):
    product_id = create_bread(client)
    other = make_token("manager", org="org-other", user="user-9")
    assert client.get(f"/products/{product_id}/stock", headers=other).status_code == 404

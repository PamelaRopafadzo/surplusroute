"""Collected pickups reduce stock (M4): pickup.completed -> DONATION stock event -> stock.updated."""
import uuid

from app.donations import handle_pickup_completed
from tests.test_products_and_events import MANAGER, create_bread, event


def _completed(product_id, quantity, org="org-bakery", event_id=None):
    return {"event_id": event_id or str(uuid.uuid4()), "event_type": "pickup.completed",
            "data": {"offer_id": "o1", "organisation_id": org, "product_id": product_id, "quantity": quantity,
                     "claimed_by_org": "org-foodbank"}}


def _stock(client, product_id):
    return client.get(f"/products/{product_id}/stock", headers=MANAGER).json()["stock"]


def test_collected_food_is_taken_off_the_shelf(client, publisher):
    bread = create_bread(client)
    event(client, bread, "STOCK_IN", 50)
    with client.session_factory() as session:
        handle_pickup_completed(session, _completed(bread, 18), publisher)
    assert _stock(client, bread) == 32
    routing_key, payload = publisher.sent[-1]
    assert routing_key == "stock.updated"
    assert (payload["data"]["type"], payload["data"]["quantity"], payload["data"]["current_stock"]) == ("DONATION", -18, 32)
    history = client.get(f"/products/{bread}/events", headers=MANAGER).json()
    assert history[-1]["type"] == "DONATION" and history[-1]["quantity"] == -18


def test_stock_never_goes_below_zero(client, publisher):
    bread = create_bread(client)
    event(client, bread, "STOCK_IN", 10)
    with client.session_factory() as session:
        handle_pickup_completed(session, _completed(bread, 25), publisher)
    assert _stock(client, bread) == 0


def test_same_pickup_is_counted_once(client, publisher):
    bread = create_bread(client)
    event(client, bread, "STOCK_IN", 50)
    completed = _completed(bread, 10, event_id="same")
    with client.session_factory() as session:
        handle_pickup_completed(session, completed, publisher)
        assert handle_pickup_completed(session, completed, publisher) == "duplicate"
    assert _stock(client, bread) == 40


def test_unknown_or_other_stores_product_is_ignored(client, publisher):
    bread = create_bread(client)
    event(client, bread, "STOCK_IN", 50)
    sent_before = len(publisher.sent)
    with client.session_factory() as session:
        assert "unknown" in handle_pickup_completed(session, _completed(bread, 10, org="org-other"), publisher)
        assert "unknown" in handle_pickup_completed(session, _completed("no-such-product", 10), publisher)
    assert _stock(client, bread) == 50 and len(publisher.sent) == sent_before


def test_other_events_are_ignored(client, publisher):
    with client.session_factory() as session:
        assert handle_pickup_completed(session, {"event_id": "x", "event_type": "offer.created", "data": {}},
                                       publisher) == "ignored"

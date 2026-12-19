"""Tests for publishing stock.updated events (M3 step 7)."""
from app.events import build_event, publish_safely
from tests.test_products_and_events import MANAGER, create_bread, event


def test_stock_change_publishes_stock_updated(client, publisher):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 50)
    assert len(publisher.sent) == 1
    routing_key, payload = publisher.sent[0]
    assert routing_key == "stock.updated"
    assert payload["event_type"] == "stock.updated"
    data = payload["data"]
    assert data["product_id"] == product_id
    assert data["quantity"] == 50
    assert data["current_stock"] == 50
    assert data["expiry_date"] == "2027-01-10"


def test_every_event_has_unique_id(client, publisher):
    product_id = create_bread(client)
    event(client, product_id, "STOCK_IN", 10)
    event(client, product_id, "SALE", 3, expiry=None)
    ids = [payload["event_id"] for _, payload in publisher.sent]
    assert len(ids) == len(set(ids)) == 2
    assert publisher.sent[1][1]["data"]["current_stock"] == 7


def test_rejected_request_publishes_nothing(client, publisher):
    product_id = create_bread(client)
    event(client, product_id, "SALE", 5, expiry=None)  # no stock: 409
    assert publisher.sent == []


def test_broker_failure_does_not_fail_the_request(client):
    class BrokenPublisher:
        def publish(self, routing_key, payload):
            raise ConnectionError("RabbitMQ is down")

    from app.events import get_publisher
    from app.main import app
    app.dependency_overrides[get_publisher] = lambda: BrokenPublisher()
    product_id = create_bread(client)
    assert event(client, product_id, "STOCK_IN", 5).status_code == 201


def test_publish_safely_reports_failure():
    class Broken:
        def publish(self, *_):
            raise ConnectionError()

    assert publish_safely(Broken(), "stock.updated", build_event("stock.updated", {})) is False

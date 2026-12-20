"""Transactional outbox (M4): an event is stored with its change and is not lost while RabbitMQ is down."""
import json

from app import outbox
from app.main import app, get_publisher
from tests.test_offers import STORE, offer_body

KEY = "offer.created"


def do_action(client):
    return client.post("/offers", json=offer_body(), headers=STORE)


class BrokenPublisher:
    def publish(self, routing_key, payload):
        raise ConnectionError("RabbitMQ is down")


def _rows(client):
    with client.session_factory() as session:
        return session.query(outbox.OutboxEvent).order_by(outbox.OutboxEvent.id).all()


def test_event_is_stored_and_marked_sent(client, publisher):
    do_action(client)
    rows = _rows(client)
    assert len(rows) == 1 and rows[0].routing_key == KEY and rows[0].sent_at is not None
    assert publisher.sent[-1][0] == KEY


def test_request_succeeds_and_event_waits_while_rabbitmq_is_down(client, publisher):
    app.dependency_overrides[get_publisher] = lambda: BrokenPublisher()
    response = do_action(client)
    assert response.status_code in (200, 201)
    rows = _rows(client)
    assert rows[-1].sent_at is None and rows[-1].attempts == 1 and "down" in rows[-1].last_error
    # RabbitMQ is back: the relay sends what was waiting, once
    with client.session_factory() as session:
        assert outbox.relay(session, publisher) == 1
        assert outbox.relay(session, publisher) == 0
        assert outbox.pending(session) == 0
    assert publisher.sent[-1][0] == KEY


def test_waiting_events_keep_their_order(client, publisher):
    app.dependency_overrides[get_publisher] = lambda: BrokenPublisher()
    do_action(client)
    do_action(client)
    with client.session_factory() as session:
        outbox.relay(session, publisher)
    ids = [p["event_id"] for _, p in publisher.sent]
    stored = [json.loads(r.payload)["event_id"] for r in _rows(client)]
    assert ids == stored


def test_health_reports_waiting_events(client):
    app.dependency_overrides[get_publisher] = lambda: BrokenPublisher()
    do_action(client)
    assert client.get("/health").json()["outbox_waiting"] == 1

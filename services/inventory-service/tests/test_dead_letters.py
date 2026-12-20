"""A consumer that cannot process an event retries it once, then moves it to the
dead-letter queue with the reason (M5). Uses a fake channel, no RabbitMQ needed."""
from types import SimpleNamespace

from app import consumer
from app.events import DEAD_LETTER_QUEUE


class FakeChannel:
    def __init__(self):
        self.acked, self.nacked, self.published, self.declared = [], [], [], []

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))

    def queue_declare(self, queue, durable):
        self.declared.append((queue, durable))

    def basic_publish(self, exchange, routing_key, body, properties):
        self.published.append((exchange, routing_key, body, properties))


class FakeSession:
    def rollback(self):
        pass

    def close(self):
        pass


def _fail(*_args, **_kwargs):
    raise ValueError("broken event")


def _deliver(monkeypatch, redelivered):
    monkeypatch.setattr(consumer, "SessionLocal", FakeSession)
    monkeypatch.setattr(consumer, "handle_pickup_completed", _fail)
    channel = FakeChannel()
    method = SimpleNamespace(delivery_tag=7, redelivered=redelivered, routing_key="some.event")
    consumer._on_message(channel, method, None, b'{"event_type": "some.event"}')
    return channel


def test_first_failure_is_retried_once(monkeypatch):
    channel = _deliver(monkeypatch, redelivered=False)
    assert channel.nacked == [(7, True)] and not channel.published and not channel.acked


def test_second_failure_goes_to_the_dead_letter_queue(monkeypatch):
    channel = _deliver(monkeypatch, redelivered=True)
    assert channel.declared == [(DEAD_LETTER_QUEUE, True)]
    exchange, queue, body, properties = channel.published[0]
    assert (exchange, queue, body) == ("", DEAD_LETTER_QUEUE, b'{"event_type": "some.event"}')
    assert properties.delivery_mode == 2
    assert properties.headers["x-failed-in"] == "inventory-service"
    assert properties.headers["x-original-routing-key"] == "some.event"
    assert properties.headers["x-error"] == "ValueError: broken event"
    assert channel.acked == [7] and not channel.nacked

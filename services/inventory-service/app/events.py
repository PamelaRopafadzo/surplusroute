"""Publishing events to RabbitMQ.

inventory-service announces every stock change as a `stock.updated` event on
the topic exchange `surplus.events`. Other services (first: forecast-service)
subscribe to it, so inventory-service never needs to know who is listening.

Every event carries a unique event_id so consumers can ignore duplicates
(idempotent consumers, M2 section 4.2).
"""
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Protocol

import pika

from app.config import settings

log = logging.getLogger(__name__)


class Publisher(Protocol):
    def publish(self, routing_key: str, payload: dict) -> None: ...


def build_event(event_type: str, data: dict, occurred_at: datetime | None = None) -> dict:
    """Wrap data in a standard envelope used by every SurplusRoute event."""
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "source": settings.service_name,
        "occurred_at": (occurred_at or datetime.now(timezone.utc)).isoformat(),
        "data": data,
    }


class RabbitPublisher:
    """Opens a short-lived connection per event: simple and robust for a prototype."""

    def __init__(self, url: str = settings.rabbitmq_url, exchange: str = settings.events_exchange):
        self.url = url
        self.exchange = exchange

    def publish(self, routing_key: str, payload: dict) -> None:
        connection = pika.BlockingConnection(pika.URLParameters(self.url))
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=self.exchange, exchange_type="topic", durable=True)
            channel.basic_publish(
                exchange=self.exchange,
                routing_key=routing_key,
                body=json.dumps(payload).encode(),
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
        finally:
            connection.close()


_publisher: Publisher = RabbitPublisher()


def get_publisher() -> Publisher:
    """FastAPI dependency, replaced by a fake publisher in the tests."""
    return _publisher


def publish_safely(publisher: Publisher, routing_key: str, payload: dict) -> bool:
    """Never let a broker problem fail the user's request.

    The stock event is already saved in the database, so the request succeeds
    even if RabbitMQ is down. M4 replaces this with a transactional outbox so
    that no event is ever lost.
    """
    try:
        publisher.publish(routing_key, payload)
        return True
    except Exception as exc:  # broker down, network error, ...
        log.warning("Could not publish %s: %s", routing_key, exc)
        return False

"""Publishing events to RabbitMQ (same envelope as the other services)."""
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


def build_event(event_type: str, data: dict) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "source": settings.service_name,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }


class RabbitPublisher:
    def __init__(self, url: str = settings.rabbitmq_url, exchange: str = settings.events_exchange):
        self.url = url
        self.exchange = exchange

    def publish(self, routing_key: str, payload: dict) -> None:
        connection = pika.BlockingConnection(pika.URLParameters(self.url))
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=self.exchange, exchange_type="topic", durable=True)
            channel.basic_publish(exchange=self.exchange, routing_key=routing_key,
                                  body=json.dumps(payload).encode(),
                                  properties=pika.BasicProperties(content_type="application/json",
                                                                  delivery_mode=2))
        finally:
            connection.close()


def publish_safely(publisher: Publisher, routing_key: str, payload: dict) -> bool:
    try:
        publisher.publish(routing_key, payload)
        return True
    except Exception as exc:
        log.warning("Could not publish %s: %s", routing_key, exc)
        return False


DEAD_LETTER_QUEUE = "surplus.dead-letters"


def handle_failure(channel, method, body: bytes, service: str, error: Exception) -> str:
    """A consumer could not process an event (M5).

    First failure: put it back on the queue for one more try, in case the
    problem was passing (e.g. the database restarting). Second failure: move
    it to the shared dead-letter queue with the reason attached, so it is kept
    for inspection and can be replayed with scripts/replay_dead_letters.py.
    Until M5 such events were dropped.
    """
    if not method.redelivered:
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
        return "retrying once"
    channel.queue_declare(queue=DEAD_LETTER_QUEUE, durable=True)
    channel.basic_publish(exchange="", routing_key=DEAD_LETTER_QUEUE, body=body, properties=pika.BasicProperties(
        delivery_mode=2, content_type="application/json",
        headers={"x-failed-in": service, "x-original-routing-key": method.routing_key,
                 "x-error": f"{type(error).__name__}: {error}"[:500],
                 "x-failed-at": datetime.now(timezone.utc).isoformat()}))
    channel.basic_ack(delivery_tag=method.delivery_tag)
    return "moved to the dead-letter queue"

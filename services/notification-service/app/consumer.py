"""Background consumer: forwards selected RabbitMQ events to WebSocket clients.

Live notifications are best-effort, so this service uses a temporary
(exclusive) queue: if it restarts, clients reconnect and reload current data
through the REST APIs instead of replaying old notifications.
"""
import json
import logging
import threading

import pika

from app.config import settings
from app.hub import hub
from app.routing import FORWARDED_EVENTS

log = logging.getLogger(__name__)


def _on_message(channel, method, _properties, body) -> None:
    try:
        hub.dispatch_from_thread(json.loads(body))
    finally:
        channel.basic_ack(delivery_tag=method.delivery_tag)


def run_forever(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
            channel = connection.channel()
            channel.exchange_declare(exchange=settings.events_exchange, exchange_type="topic", durable=True)
            queue = channel.queue_declare(queue="", exclusive=True).method.queue
            for routing_key in FORWARDED_EVENTS:
                channel.queue_bind(queue=queue, exchange=settings.events_exchange, routing_key=routing_key)
            channel.basic_consume(queue=queue, on_message_callback=_on_message)
            log.info("Forwarding %s to WebSocket clients", ", ".join(FORWARDED_EVENTS))
            while not stop.is_set():
                connection.process_data_events(time_limit=1)
            connection.close()
        except Exception as exc:
            log.warning("RabbitMQ unavailable (%s); retrying in 5 s", exc)
            stop.wait(5)


def start() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=run_forever, args=(stop,), daemon=True, name="event-forwarder").start()
    return stop

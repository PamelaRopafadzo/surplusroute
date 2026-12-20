"""Background consumer for pickup.completed (durable queue, manual acks, reconnects)."""
import json
import logging
import threading

import pika

from app.config import settings
from app.db import SessionLocal
from app.donations import handle_pickup_completed
from app.events import RabbitPublisher, handle_failure

log = logging.getLogger(__name__)
QUEUE = "inventory-service.pickups"


def _on_message(channel, method, _properties, body) -> None:
    db = SessionLocal()
    try:
        log.info(handle_pickup_completed(db, json.loads(body), RabbitPublisher()))
        channel.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as error:
        db.rollback()
        outcome = handle_failure(channel, method, body, "inventory-service", error)
        log.exception("Failed to process event (%s)", outcome)
    finally:
        db.close()


def run_forever(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
            channel = connection.channel()
            channel.exchange_declare(exchange=settings.events_exchange, exchange_type="topic", durable=True)
            channel.queue_declare(queue=QUEUE, durable=True)
            channel.queue_bind(queue=QUEUE, exchange=settings.events_exchange, routing_key="pickup.completed")
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE, on_message_callback=_on_message)
            log.info("Listening for pickup.completed on %s", QUEUE)
            while not stop.is_set():
                connection.process_data_events(time_limit=1)
            connection.close()
        except Exception as exc:
            log.warning("RabbitMQ unavailable (%s); retrying in 5 s", exc)
            stop.wait(5)


def start() -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    thread = threading.Thread(target=run_forever, args=(stop,), daemon=True, name="pickup-consumer")
    thread.start()
    return thread, stop

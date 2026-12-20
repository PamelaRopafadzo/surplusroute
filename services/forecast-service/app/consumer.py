"""Background consumer: listens for stock.updated on RabbitMQ.

Uses a durable queue so events wait while the service is down, manual
acknowledgements so an event is only removed after it was processed, and
reconnects automatically if RabbitMQ restarts.
"""
import json
import logging
import threading

import pika

from app.config import settings
from app.db import SessionLocal
from app.events import RabbitPublisher, handle_failure
from app.pipeline import handle_stock_updated

log = logging.getLogger(__name__)
QUEUE = "forecast-service.stock-updated"


def _on_message(channel, method, _properties, body) -> None:
    db = SessionLocal()
    try:
        result = handle_stock_updated(db, json.loads(body), RabbitPublisher())
        log.info("stock.updated processed: %s", result)
        channel.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as error:
        db.rollback()
        outcome = handle_failure(channel, method, body, "forecast-service", error)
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
            channel.queue_bind(queue=QUEUE, exchange=settings.events_exchange, routing_key="stock.updated")
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE, on_message_callback=_on_message)
            log.info("Listening for stock.updated on %s", QUEUE)
            while not stop.is_set():
                connection.process_data_events(time_limit=1)
            connection.close()
        except Exception as exc:
            log.warning("RabbitMQ unavailable (%s); retrying in 5 s", exc)
            stop.wait(5)


def start() -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    thread = threading.Thread(target=run_forever, args=(stop,), daemon=True, name="stock-consumer")
    thread.start()
    return thread, stop

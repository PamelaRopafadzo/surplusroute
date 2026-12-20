"""A broken event is not lost: after one retry it is kept in the dead-letter queue (M5).

Talks to RabbitMQ directly (port 5672, published by docker compose).
RABBITMQ_URL defaults to the values in .env.example.
"""
import json
import os
import time
import uuid

import pika
import pytest

URL = os.environ.get("RABBITMQ_URL", "amqp://surplusroute:surplus123@localhost:5672/")
QUEUE = "surplus.dead-letters"


@pytest.fixture()
def channel():
    try:
        connection = pika.BlockingConnection(pika.URLParameters(URL))
    except pika.exceptions.AMQPError:
        pytest.skip(f"RabbitMQ is not reachable at {URL}")
    yield connection.channel()
    connection.close()


def _find(channel, event_id, timeout=20):
    """Takes our event out of the dead-letter queue; puts everything else back."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        others, found = [], None
        while True:
            method, properties, body = channel.basic_get(queue=QUEUE)
            if method is None:
                break
            if json.loads(body).get("event_id") == event_id:
                channel.basic_ack(method.delivery_tag)
                found = properties.headers
                break
            others.append(method.delivery_tag)
        for tag in others:
            channel.basic_nack(tag, requeue=True)
        if found:
            return found
        time.sleep(0.5)
    return None


def test_a_broken_event_ends_up_in_the_dead_letter_queue(channel):
    channel.queue_declare(queue=QUEUE, durable=True)
    event_id = f"broken-{uuid.uuid4()}"
    # offer.created without the offer's details: matching-service cannot process it
    channel.basic_publish(exchange="surplus.events", routing_key="offer.created",
                          body=json.dumps({"event_type": "offer.created", "event_id": event_id, "data": {}}),
                          properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"))
    headers = _find(channel, event_id)
    assert headers, "the broken event was not kept"
    assert headers["x-failed-in"] == "matching-service"
    assert headers["x-original-routing-key"] == "offer.created"
    assert headers["x-error"].startswith("KeyError")

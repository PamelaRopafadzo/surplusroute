"""Look at, or replay, events that a service could not process.

A consumer retries a failing event once; if it fails again it is moved to the
`surplus.dead-letters` queue with the reason attached (M5).

    python scripts/dead_letters.py            # list them (they stay in the queue)
    python scripts/dead_letters.py --replay   # send them back to the services, e.g. after a fix

Needs `pip install pika`. RABBITMQ_URL defaults to the values in .env.example.
"""
import json
import os
import sys

import pika

URL = os.environ.get("RABBITMQ_URL", "amqp://surplusroute:surplus123@localhost:5672/")
QUEUE = "surplus.dead-letters"
EXCHANGE = "surplus.events"


def main() -> None:
    replay = "--replay" in sys.argv
    connection = pika.BlockingConnection(pika.URLParameters(URL))
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE, durable=True)
    count = channel.queue_declare(queue=QUEUE, durable=True, passive=True).method.message_count
    print(f"{count} dead letter(s) in {QUEUE}")
    for _ in range(count):
        method, properties, body = channel.basic_get(queue=QUEUE)
        if method is None:
            break
        headers = properties.headers or {}
        try:
            event = json.loads(body)
        except ValueError:
            event = {}
        print(f"- {headers.get('x-failed-at', '?')}  {headers.get('x-failed-in', '?')}  "
              f"{headers.get('x-original-routing-key', '?')}  event {event.get('event_id', '?')}\n"
              f"    {headers.get('x-error', '')}")
        if replay:
            channel.basic_publish(exchange=EXCHANGE, routing_key=headers.get("x-original-routing-key", ""), body=body,
                                  properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"))
            channel.basic_ack(method.delivery_tag)
    if replay:
        print("replayed to", EXCHANGE)
    connection.close()               # anything not acknowledged goes back to the queue


if __name__ == "__main__":
    main()

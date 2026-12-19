"""Print every SurplusRoute event as it arrives on RabbitMQ.

Useful for demos and debugging before the consuming services exist.

    pip install pika
    python scripts/watch_events.py            # all events
    python scripts/watch_events.py stock.*    # only stock events

Connection settings come from the RABBITMQ_URL environment variable
(default: amqp://surplusroute:change-me@localhost:5672/).
"""
import json
import os
import sys

import pika

URL = os.getenv("RABBITMQ_URL", "amqp://surplusroute:change-me@localhost:5672/")
EXCHANGE = "surplus.events"
PATTERN = sys.argv[1] if len(sys.argv) > 1 else "#"   # '#' matches every routing key


def main() -> None:
    connection = pika.BlockingConnection(pika.URLParameters(URL))
    channel = connection.channel()
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    # A temporary queue that disappears when this script stops
    queue = channel.queue_declare(queue="", exclusive=True).method.queue
    channel.queue_bind(exchange=EXCHANGE, queue=queue, routing_key=PATTERN)
    print(f"Watching '{PATTERN}' on {EXCHANGE}. Press Ctrl+C to stop.")

    def on_message(_channel, method, _properties, body):
        print(f"\n[{method.routing_key}]")
        print(json.dumps(json.loads(body), indent=2))

    channel.basic_consume(queue=queue, on_message_callback=on_message, auto_ack=True)
    try:
        channel.start_consuming()
    except KeyboardInterrupt:
        connection.close()


if __name__ == "__main__":
    main()

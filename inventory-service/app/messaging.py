# inventory-service/app/messaging.py
import json
import os
import threading

import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RESPONSE_QUEUE = "orchestrator_responses"


class MessageConsumer(threading.Thread):
    def __init__(self, queue_name: str, handler):
        super().__init__(daemon=True)
        self._queue = queue_name
        self._handler = handler
        self._connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST)
        )
        self._channel = self._connection.channel()
        self._channel.queue_declare(queue=self._queue, durable=True)
        self._channel.queue_declare(queue=RESPONSE_QUEUE, durable=True)

    def run(self):
        self._channel.basic_consume(
            queue=self._queue,
            on_message_callback=self._on_message,
            auto_ack=False,
        )
        self._channel.start_consuming()

    def _on_message(self, ch, method, _properties, body):
        try:
            msg = json.loads(body)
            response = self._handler(msg)
            if response:
                ch.basic_publish(
                    exchange="",
                    routing_key=RESPONSE_QUEUE,
                    body=json.dumps(response).encode(),
                    properties=pika.BasicProperties(delivery_mode=2),
                )
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            print(f"[{self._queue}] Error: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

    def stop(self):
        self._channel.stop_consuming()
        self._connection.close()

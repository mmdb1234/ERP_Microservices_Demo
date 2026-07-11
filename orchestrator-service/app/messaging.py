# orchestrator-service/app/messaging.py
import json
import os
import threading
from typing import Callable

import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")

RESPONSE_QUEUE = "orchestrator_responses"


class MessagePublisher:
    def __init__(self):
        self._connection = None
        self._channel = None

    def connect(self):
        self._connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST)
        )
        self._channel = self._connection.channel()
        self._channel.queue_declare(queue=RESPONSE_QUEUE, durable=True)

    def publish(self, queue: str, message: dict):
        if not self._channel:
            self.connect()
        self._channel.queue_declare(queue=queue, durable=True)
        self._channel.basic_publish(
            exchange="",
            routing_key=queue,
            body=json.dumps(message).encode(),
            properties=pika.BasicProperties(delivery_mode=2),
        )

    def close(self):
        if self._connection:
            self._connection.close()


class ResponseConsumer(threading.Thread):
    def __init__(self, callback: Callable):
        super().__init__(daemon=True)
        self._callback = callback
        self._connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST)
        )
        self._channel = self._connection.channel()
        self._channel.queue_declare(queue=RESPONSE_QUEUE, durable=True)

    def run(self):
        self._channel.basic_consume(
            queue=RESPONSE_QUEUE,
            on_message_callback=self._on_message,
            auto_ack=True,
        )
        self._channel.start_consuming()

    def _on_message(self, _ch, _method, _properties, body):
        try:
            msg = json.loads(body)
            self._callback(msg)
        except Exception as e:
            print(f"[ResponseConsumer] Error: {e}")

    def stop(self):
        self._channel.stop_consuming()
        self._connection.close()

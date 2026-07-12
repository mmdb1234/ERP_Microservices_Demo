# core/messaging/base.py
"""Base messaging infrastructure — connection management, heartbeat, reconnection."""

import json
import logging
import os
import ssl
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
from typing import Any, Callable, Optional

import pika
from pika.adapters.asyncio_connection import AsyncioConnection

logger = logging.getLogger("erp.messaging")

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")
RABBITMQ_VHOST = os.getenv("RABBITMQ_VHOST", "/")
RABBITMQ_SSL = os.getenv("RABBITMQ_SSL", "false").lower() == "true"

RABBITMQ_HEARTBEAT = int(os.getenv("RABBITMQ_HEARTBEAT", "60"))
RABBITMQ_CONNECTION_ATTEMPTS = int(os.getenv("RABBITMQ_CONNECTION_ATTEMPTS", "5"))
RABBITMQ_RETRY_DELAY = int(os.getenv("RABBITMQ_RETRY_DELAY", "1"))

RESPONSE_QUEUE = os.getenv("RESPONSE_QUEUE", "orchestrator_responses")
DLQ_SUFFIX = os.getenv("DLQ_SUFFIX", ".dlq")


class MessageState(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    RETRY = "retry"


@dataclass
class MessageEnvelope:
    body: dict
    correlation_id: str = ""
    workflow_id: str = ""
    action: str = ""
    timestamp: float = 0.0
    retry_count: int = 0
    state: MessageState = MessageState.PENDING
    priority: int = 5
    compression: bool = False

    @classmethod
    def from_bytes(cls, data: bytes) -> "MessageEnvelope":
        raw = json.loads(data)
        return cls(
            body=raw.get("body", raw),
            correlation_id=raw.get("correlation_id", ""),
            workflow_id=raw.get("workflow_id", ""),
            action=raw.get("action", ""),
            timestamp=raw.get("timestamp", time.time()),
            retry_count=raw.get("retry_count", 0),
            state=MessageState(raw.get("state", "pending")),
            priority=raw.get("priority", 5),
            compression=raw.get("compression", False),
        )

    def to_bytes(self) -> bytes:
        return json.dumps({
            "body": self.body,
            "correlation_id": self.correlation_id,
            "workflow_id": self.workflow_id,
            "action": self.action,
            "timestamp": self.timestamp or time.time(),
            "retry_count": self.retry_count,
            "state": self.state.value,
            "priority": self.priority,
            "compression": self.compression,
        }).encode()


def exponential_backoff(attempt: int, base: float = 1.0, max_delay: float = 16.0) -> float:
    delay = min(base * (2 ** (attempt - 1)), max_delay)
    jitter = delay * 0.1 * (hash(str(attempt)) % 100) / 100
    return delay + jitter


def with_connection_retry(func: Callable) -> Callable:
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        last_exc = None
        for attempt in range(1, RABBITMQ_CONNECTION_ATTEMPTS + 1):
            try:
                return func(self, *args, **kwargs)
            except (pika.exceptions.AMQPConnectionError,
                    pika.exceptions.ChannelClosed,
                    ConnectionResetError) as e:
                last_exc = e
                delay = exponential_backoff(attempt, RABBITMQ_RETRY_DELAY)
                logger.warning(
                    "Connection attempt %d/%d failed: %s. Retrying in %.1fs",
                    attempt, RABBITMQ_CONNECTION_ATTEMPTS, e, delay,
                    extra={"attempt": attempt, "max_attempts": RABBITMQ_CONNECTION_ATTEMPTS},
                )
                time.sleep(delay)
        logger.error("All connection attempts exhausted")
        raise last_exc  # type: ignore
    return wrapper


class BaseMessaging:
    """Foundation class with connection pooling, heartbeat, and automatic reconnection."""

    def __init__(self, service_name: str = ""):
        self.service_name = service_name
        self._connection: Optional[pika.BlockingConnection] = None
        self._channel: Optional[pika.channel.Channel] = None
        self._closed = False

    @property
    def connection_params(self) -> pika.ConnectionParameters:
        ssl_opts = None
        if RABBITMQ_SSL:
            ssl_opts = pika.SSLOptions(ssl.create_default_context())

        return pika.ConnectionParameters(
            host=RABBITMQ_HOST,
            port=RABBITMQ_PORT,
            virtual_host=RABBITMQ_VHOST,
            credentials=pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS),
            heartbeat=RABBITMQ_HEARTBEAT,
            blocked_connection_timeout=30,
            ssl_options=ssl_opts,
            connection_attempts=3,
            retry_delay=1,
        )

    @with_connection_retry
    def connect(self) -> None:
        if self._connection and self._connection.is_open:
            return
        self._connection = pika.BlockingConnection(self.connection_params)
        self._channel = self._connection.channel()
        self._channel.confirm_delivery()
        logger.info(
            "Connected to RabbitMQ",
            extra={"service": self.service_name, "host": RABBITMQ_HOST},
        )

    def ensure_connection(self) -> None:
        if self._closed:
            raise RuntimeError("Messaging instance is closed")
        if not self._connection or not self._connection.is_open:
            self.connect()

    def declare_queue(self, queue: str, dlq: bool = True) -> None:
        self.ensure_connection()
        self._channel.queue_declare(queue=queue, durable=True, arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": f"{queue}{DLQ_SUFFIX}",
        } if dlq else {})
        if dlq:
            self._channel.queue_declare(
                queue=f"{queue}{DLQ_SUFFIX}", durable=True,
                arguments={"x-message-ttl": 86400000},
            )

    def declare_response_queue(self) -> None:
        self.declare_queue(RESPONSE_QUEUE, dlq=True)

    def health(self) -> dict:
        return {
            "service": self.service_name,
            "connected": bool(self._connection and self._connection.is_open),
            "channel_open": bool(self._channel and self._channel.is_open),
            "host": RABBITMQ_HOST,
            "port": RABBITMQ_PORT,
        }

    def close(self) -> None:
        self._closed = True
        try:
            if self._channel and self._channel.is_open:
                self._channel.close()
        except Exception:
            pass
        try:
            if self._connection and self._connection.is_open:
                self._connection.close()
        except Exception:
            pass
        logger.info("Messaging connection closed", extra={"service": self.service_name})

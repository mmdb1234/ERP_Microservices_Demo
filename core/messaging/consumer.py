# core/messaging/consumer.py
"""Optimized consumer with concurrent workers, DLQ, dedup, rate limiting."""

import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Set

import pika

from .base import (
    BaseMessaging, DLQ_SUFFIX, RESPONSE_QUEUE,
    MessageEnvelope, MessageState, exponential_backoff,
)
from .circuit_breaker import CircuitBreaker, CircuitState
from .metrics import registry, track_message
from .retry import RetryPolicy, RetryDecision

logger = logging.getLogger("erp.messaging.consumer")

MAX_WORKERS = int(os.getenv("CONSUMER_MAX_WORKERS", "10"))
MAX_BATCH_SIZE = int(os.getenv("CONSUMER_BATCH_SIZE", "100"))
RATE_LIMIT_PER_SEC = int(os.getenv("CONSUMER_RATE_LIMIT", "50"))


@dataclass
class ConsumerConfig:
    queue: str
    handler: Callable
    max_workers: int = MAX_WORKERS
    batch_size: int = MAX_BATCH_SIZE
    rate_limit: int = RATE_LIMIT_PER_SEC
    prefetch_count: int = MAX_WORKERS * 2
    retry_policy: RetryPolicy = field(default_factory=lambda: RetryPolicy())
    enable_dlq: bool = True
    enable_dedup: bool = True


class DeduplicationFilter:
    """In-memory dedup for recent message IDs (TTL-based)."""

    def __init__(self, ttl: float = 60.0):
        self._seen: Dict[str, float] = {}
        self._ttl = ttl
        self._lock = threading.Lock()

    def is_duplicate(self, correlation_id: str) -> bool:
        now = time.time()
        with self._lock:
            if correlation_id in self._seen:
                if now - self._seen[correlation_id] < self._ttl:
                    return True
            self._seen[correlation_id] = now
            self._expire(now)
        return False

    def _expire(self, now: float) -> None:
        stale = [k for k, ts in self._seen.items() if now - ts > self._ttl]
        for k in stale:
            del self._seen[k]


class MessageConsumer(BaseMessaging):
    """High-performance consumer with concurrent processing, DLQ, and rate limiting."""

    def __init__(self, config: ConsumerConfig, service_name: str = ""):
        super().__init__(service_name or config.queue)
        self.config = config
        self._executor = ThreadPoolExecutor(max_workers=config.max_workers)
        self._circuit_breaker = CircuitBreaker(name=config.queue)
        self._dedup = DeduplicationFilter() if config.enable_dedup else None
        self._running = False
        self._rate_limit_interval = 1.0 / max(config.rate_limit, 1)
        self._last_process_time = 0.0
        self._consumer_tag: Optional[str] = None
        self._batch: list = []
        self._consumer_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self.connect()
        self.declare_queue(self.config.queue)
        self.declare_response_queue()
        self._running = True
        self._channel.basic_qos(prefetch_count=self.config.prefetch_count)
        self._consumer_tag = self._channel.basic_consume(
            queue=self.config.queue,
            on_message_callback=self._on_message,
            auto_ack=False,
        )
        logger.info(
            "Consumer started on %s (workers=%d, batch=%d, rate=%d/s)",
            self.config.queue, self.config.max_workers,
            self.config.batch_size, self.config.rate_limit,
        )
        self._consumer_thread = threading.Thread(
        target=self._consume_loop,
        daemon=True,
        name=f"{self.config.queue}-consumer",
    )

        self._consumer_thread.start()

    def _consume_loop(self) -> None:
        try:
            while self._running:
                self._connection.process_data_events(time_limit=1)
        except Exception:
            if self._running:
                logger.exception("Consumer loop crashed, reconnecting")
                self.connect()
                self._consumer_tag = self._channel.basic_consume(
                    queue=self.config.queue,
                    on_message_callback=self._on_message,
                    auto_ack=False,
                )
                self._consume_loop()

    def _on_message(self, ch, method, properties, body) -> None:
        if not self._running:
            ch.basic_nack(method.delivery_tag, requeue=True)
            return

        envelope = MessageEnvelope.from_bytes(body)

        if self._dedup and self._dedup.is_duplicate(envelope.correlation_id):
            logger.debug("Duplicate message skipped: %s", envelope.correlation_id)
            ch.basic_ack(method.delivery_tag)
            return

        self._rate_limit()

        self._executor.submit(self._process, ch, method, envelope)

    def _rate_limit(self) -> None:
        elapsed = time.time() - self._last_process_time
        if elapsed < self._rate_limit_interval:
            time.sleep(self._rate_limit_interval - elapsed)
        self._last_process_time = time.time()

    def _process(self, ch, method, envelope: MessageEnvelope) -> None:
        start = time.time()
        success = False
        try:
            if self._circuit_breaker.state == CircuitState.OPEN:
                logger.warning("Circuit open, sending to DLQ: %s", envelope.correlation_id)
                self._send_to_dlq(ch, method, envelope)
                return

            result = self._circuit_breaker.call(self.config.handler, envelope.body)

            if not result:
                raise ValueError("Handler returned False")

            self._publish_response(envelope)
            ch.basic_ack(method.delivery_tag)
            success = True
            registry.counter(f"consumer_{self.config.queue}_processed").inc()
        except Exception as e:
            self._handle_failure(ch, method, envelope, e)
        finally:
            duration = time.time() - start
            track_message(self.config.queue, envelope.action, duration, success)

    def _handle_failure(self, ch, method, envelope: MessageEnvelope, error: Exception) -> None:
        envelope.retry_count += 1
        decision = self.config.retry_policy.should_retry(envelope.retry_count, error)

        logger.warning(
            "Message %s failed (retry=%d/%d, decision=%s): %s",
            envelope.correlation_id, envelope.retry_count,
            self.config.retry_policy.max_retries, decision.value, error,
        )

        if decision == RetryDecision.RETRY:
            delay = self.config.retry_policy.delay(envelope.retry_count)
            time.sleep(delay)
            ch.basic_nack(method.delivery_tag, requeue=True)
        elif decision == RetryDecision.DLQ:
            self._send_to_dlq(ch, method, envelope)
        else:
            ch.basic_ack(method.delivery_tag)

        registry.counter(f"consumer_{self.config.queue}_errors").inc()

    def _send_to_dlq(self, ch, method, envelope: MessageEnvelope) -> None:
        dlq_queue = f"{self.config.queue}{DLQ_SUFFIX}"
        envelope.state = MessageState.FAILED
        ch.basic_publish(
            exchange="", routing_key=dlq_queue,
            body=envelope.to_bytes(),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        ch.basic_ack(method.delivery_tag)
        logger.info("Message sent to DLQ: %s", envelope.correlation_id)

    def _publish_response(self, envelope: MessageEnvelope) -> None:
        if not envelope.correlation_id:
            return
        response = {
            "success": True,
            "workflow_id": envelope.workflow_id,
            "correlation_id": envelope.correlation_id,
            "action": envelope.action,
        }
        self._channel.basic_publish(
            exchange="", routing_key=RESPONSE_QUEUE,
            body=json.dumps(response).encode(),
            properties=pika.BasicProperties(delivery_mode=2),
        )

    def stop(self) -> None:
        if self._consumer_thread:
            self._consumer_thread.join(timeout=5)
        self._running = False
        self._executor.shutdown(wait=True)
        if self._consumer_tag and self._channel:
            try:
                self._channel.basic_cancel(self._consumer_tag)
            except Exception:
                pass
        self.close()
        logger.info("Consumer stopped: %s", self.config.queue)

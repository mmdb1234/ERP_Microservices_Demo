# core/messaging/producer.py
"""Async producer with correlation tracking, persistence, and compression."""

import gzip
import json
import logging
import os
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

import pika

from .base import BaseMessaging, MessageEnvelope, MessageState, with_connection_retry
from .metrics import registry, track_message
from .retry import RetryPolicy, with_retry

logger = logging.getLogger("erp.messaging.producer")

MAX_PUBLISH_WORKERS = int(os.getenv("PRODUCER_MAX_WORKERS", "4"))
COMPRESSION_THRESHOLD = int(os.getenv("PRODUCER_COMPRESSION_THRESHOLD", "10240"))


@dataclass
class DeliveryReceipt:
    correlation_id: str
    success: bool
    timestamp: float
    routing_key: str
    error: Optional[str] = None


class MessageProducer(BaseMessaging):
    """Optimized producer with async publishing, correlation tracking, compression."""

    def __init__(self, service_name: str = ""):
        super().__init__(service_name)
        self._callbacks: Dict[str, Callable] = {}
        self._futures: Dict[str, Future] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=MAX_PUBLISH_WORKERS)

    @with_retry()
    def publish(
        self,
        queue: str,
        body: dict,
        correlation_id: Optional[str] = None,
        workflow_id: str = "",
        action: str = "",
        priority: int = 5,
        callback: Optional[Callable] = None,
        compress: bool = False,
    ) -> str:
        self.ensure_connection()
        self.declare_queue(queue)

        cid = correlation_id or str(uuid.uuid4())
        envelope = MessageEnvelope(
            body=body,
            correlation_id=cid,
            workflow_id=workflow_id,
            action=action,
            priority=priority,
            timestamp=time.time(),
        )

        payload = envelope.to_bytes()

        if compress and len(payload) > COMPRESSION_THRESHOLD:
            payload = gzip.compress(payload)
            envelope.compression = True
            payload = envelope.to_bytes()

        props = pika.BasicProperties(
            delivery_mode=2,
            priority=priority,
            correlation_id=cid,
            timestamp=int(time.time()),
            content_encoding="gzip" if envelope.compression else None,
        )

        self._channel.basic_publish(
            exchange="",
            routing_key=queue,
            body=payload,
            properties=props,
            mandatory=True,
        )

        if callback:
            with self._lock:
                self._callbacks[cid] = callback

        start = time.time()
        track_message(self.service_name or "producer", action or "publish", time.time() - start, True)
        registry.counter(f"producer_{queue}_published").inc()

        logger.debug(
            "Published to %s: correlation_id=%s action=%s priority=%d",
            queue, cid, action, priority,
        )

        return cid

    def publish_with_receipt(
        self,
        queue: str,
        body: dict,
        **kwargs,
    ) -> DeliveryReceipt:
        """Publish and return a delivery receipt."""
        start = time.time()
        cid = str(uuid.uuid4())
        try:
            self.publish(queue, body, correlation_id=cid, **kwargs)
            return DeliveryReceipt(
                correlation_id=cid,
                success=True,
                timestamp=start,
                routing_key=queue,
            )
        except Exception as e:
            return DeliveryReceipt(
                correlation_id=cid,
                success=False,
                timestamp=start,
                routing_key=queue,
                error=str(e),
            )

    def publish_batch(
        self,
        queue: str,
        messages: list[dict],
        workflow_id: str = "",
    ) -> list[DeliveryReceipt]:
        """Publish multiple messages efficiently."""
        self.ensure_connection()
        self.declare_queue(queue)

        receipts = []
        for msg in messages:
            receipt = self.publish_with_receipt(queue, msg, workflow_id=workflow_id)
            receipts.append(receipt)
        return receipts

    def check_health(self) -> dict:
        base = self.health()
        base.update({
            "pending_callbacks": len(self._callbacks),
        })
        return base

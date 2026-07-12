# core/messaging/retry.py
"""Retry policies with exponential backoff, jitter, and max attempts."""

import time
import random
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import Callable, Optional

logger = logging.getLogger("erp.messaging.retry")


class RetryDecision(Enum):
    RETRY = "retry"
    DLQ = "dlq"
    DISCARD = "discard"


@dataclass
class RetryPolicy:
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 16.0
    multiplier: float = 2.0
    jitter: bool = True
    retryable_exceptions: tuple = (
        ConnectionError, TimeoutError, OSError,
    )

    def delay(self, attempt: int) -> float:
        d = min(self.base_delay * (self.multiplier ** (attempt - 1)), self.max_delay)
        if self.jitter:
            d += d * 0.1 * random.random()
        return d

    def should_retry(self, attempt: int, exception: Optional[Exception] = None) -> RetryDecision:
        if attempt >= self.max_retries:
            logger.warning("Max retries (%d) exhausted", self.max_retries)
            return RetryDecision.DLQ
        if exception and not isinstance(exception, self.retryable_exceptions):
            logger.warning("Non-retryable exception: %s", exception)
            return RetryDecision.DLQ
        return RetryDecision.RETRY

    def sleep(self, attempt: int) -> None:
        d = self.delay(attempt)
        logger.debug("Retry sleep %.2fs (attempt %d/%d)", d, attempt, self.max_retries)
        time.sleep(d)


DEFAULT_RETRY = RetryPolicy()
FAST_RETRY = RetryPolicy(max_retries=2, base_delay=0.5, max_delay=4.0)
SLOW_RETRY = RetryPolicy(max_retries=5, base_delay=2.0, max_delay=30.0)


def with_retry(policy: RetryPolicy = DEFAULT_RETRY):
    """Decorator: apply retry policy to a function."""
    def decorator(func: Callable):
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(1, policy.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exc = e
                    decision = policy.should_retry(attempt, e)
                    if decision == RetryDecision.DLQ:
                        break
                    policy.sleep(attempt)
            raise last_exc  # type: ignore
        return wrapper
    return decorator

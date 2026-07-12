# core/messaging/metrics.py
"""Prometheus-compatible metrics collection for messaging."""

import time
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List

_lock = threading.Lock()


@dataclass
class Counter:
    _count: int = 0

    def inc(self, n: int = 1) -> None:
        with _lock:
            self._count += n

    def value(self) -> int:
        with _lock:
            return self._count

    def reset(self) -> None:
        with _lock:
            self._count = 0


@dataclass
class Histogram:
    _values: List[float] = field(default_factory=list)
    _max_size: int = 1000

    def observe(self, value: float) -> None:
        with _lock:
            self._values.append(value)
            if len(self._values) > self._max_size:
                self._values.pop(0)

    def percentiles(self) -> Dict[str, float]:
        with _lock:
            if not self._values:
                return {"p50": 0, "p95": 0, "p99": 0}
            sorted_v = sorted(self._values)
            n = len(sorted_v)
            return {
                "p50": sorted_v[int(n * 0.50)],
                "p95": sorted_v[int(n * 0.95)],
                "p99": sorted_v[int(n * 0.99)],
            }

    def count(self) -> int:
        with _lock:
            return len(self._values)


class MetricsRegistry:
    """Thread-safe metrics registry."""

    def __init__(self):
        self._counters: Dict[str, Counter] = defaultdict(Counter)
        self._histograms: Dict[str, Histogram] = defaultdict(Histogram)
        self._queue_depths: Dict[str, int] = {}

    def counter(self, name: str) -> Counter:
        return self._counters[name]

    def histogram(self, name: str) -> Histogram:
        return self._histograms[name]

    def set_queue_depth(self, queue: str, depth: int) -> None:
        self._queue_depths[queue] = depth

    def snapshot(self) -> dict:
        result = {}
        for name, c in self._counters.items():
            result[f"counter_{name}"] = c.value()
        for name, h in self._histograms.items():
            result[f"histogram_{name}"] = h.percentiles()
        result["queue_depths"] = dict(self._queue_depths)
        return result

    def prometheus_format(self) -> str:
        lines = []
        for name, c in self._counters.items():
            lines.append(f"# HELP erp_{name} Counter")
            lines.append(f"# TYPE erp_{name} counter")
            lines.append(f'erp_{name}{{service="erp"}} {c.value()}')
        for name, h in self._histograms.items():
            p = h.percentiles()
            lines.append(f"# HELP erp_{name}_latency Latency histogram")
            lines.append(f"# TYPE erp_{name}_latency summary")
            for quantile, val in p.items():
                lines.append(
                    f'erp_{name}_latency{{service="erp",quantile="{quantile}"}} {val}'
                )
        return "\n".join(lines)


registry = MetricsRegistry()


def track_message(service: str, action: str, duration: float, success: bool):
    registry.counter(f"{service}_messages_total").inc()
    registry.histogram(f"{service}_processing_time").observe(duration)
    if success:
        registry.counter(f"{service}_messages_success").inc()
    else:
        registry.counter(f"{service}_messages_failed").inc()
    registry.counter(f"{service}_messages_{action}_total").inc()

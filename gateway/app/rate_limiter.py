# gateway/app/rate_limiter.py
import time
from collections import defaultdict


class RateLimiter:
    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.clients: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, client_id: str) -> bool:
        now = time.time()
        window = 60.0

        self.clients[client_id] = [
            t for t in self.clients[client_id] if now - t < window
        ]

        if len(self.clients[client_id]) >= self.requests_per_minute:
            return False

        self.clients[client_id].append(now)
        return True

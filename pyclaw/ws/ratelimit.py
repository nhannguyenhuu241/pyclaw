"""Rate limiting for WebSocket connections.

Token-bucket rate limiter per client ID.
Mirrors Go's internal/gateway/ratelimit.go.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class TokenBucket:
    rate: float        # tokens per second
    capacity: float    # max burst
    _tokens: float = field(init=False)
    _last: float = field(default_factory=time.monotonic, init=False)

    def __post_init__(self):
        self._tokens = self.capacity

    def allow(self) -> bool:
        now = time.monotonic()
        elapsed = now - self._last
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
        self._last = now
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False


class RateLimiter:
    def __init__(self, rate: float = 10.0, burst: int = 30) -> None:
        """
        rate: messages allowed per second per client
        burst: max burst size
        """
        self._rate = rate
        self._burst = burst
        self._buckets: dict[str, TokenBucket] = {}
        self._enabled = rate > 0

    def allow(self, client_id: str) -> bool:
        if not self._enabled:
            return True
        if client_id not in self._buckets:
            self._buckets[client_id] = TokenBucket(rate=self._rate, capacity=self._burst)
        return self._buckets[client_id].allow()

    def remove(self, client_id: str) -> None:
        self._buckets.pop(client_id, None)

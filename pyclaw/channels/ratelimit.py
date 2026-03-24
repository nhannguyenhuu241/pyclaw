"""Webhook rate limiter — sliding window.

Mirrors Go internal/channels/ratelimit.go.
Prevents memory exhaustion by capping tracked keys at MAX_TRACKED_KEYS.
Thread-safe via asyncio.Lock.
"""
from __future__ import annotations

import threading
import time
from collections import deque

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.ratelimit")

MAX_TRACKED_KEYS = 4096
RATE_LIMIT_WINDOW = 60.0   # seconds
RATE_LIMIT_MAX_HITS = 30


class WebhookRateLimiter:
    """Bounded sliding-window rate limiter for webhook endpoints.

    Keys beyond MAX_TRACKED_KEYS cause eviction of oldest key (LRU-like).
    Thread-safe via threading.Lock (safe for both sync and asyncio contexts).
    """

    def __init__(
        self,
        window: float = RATE_LIMIT_WINDOW,
        max_hits: int = RATE_LIMIT_MAX_HITS,
    ) -> None:
        self._window = window
        self._max_hits = max_hits
        # key → deque of hit timestamps
        self._buckets: dict[str, deque[float]] = {}
        # insertion-order tracking for bounded eviction
        self._order: deque[str] = deque()
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Return True if the key is within rate limits, False otherwise.

        Records the hit if allowed.
        """
        now = time.time()
        cutoff = now - self._window

        with self._lock:
            if key not in self._buckets:
                if len(self._buckets) >= MAX_TRACKED_KEYS:
                    # Evict oldest tracked key
                    while self._order:
                        oldest = self._order.popleft()
                        if oldest in self._buckets:
                            del self._buckets[oldest]
                            break
                self._buckets[key] = deque()
                self._order.append(key)

            hits = self._buckets[key]
            # Prune stale timestamps
            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= self._max_hits:
                logger.warning(
                    "ratelimit.exceeded",
                    key=key,
                    hits=len(hits),
                    max_hits=self._max_hits,
                )
                return False

            hits.append(now)
            return True

    def reset(self, key: str) -> None:
        """Clear rate-limit history for a key."""
        with self._lock:
            self._buckets.pop(key, None)

"""Bus event deduplication."""
from __future__ import annotations
import time


class EventDedupe:
    """Deduplicates events within a time window to prevent duplicates."""

    def __init__(self, window_seconds: float = 1.0):
        self._seen: dict[str, float] = {}
        self._window = window_seconds

    def is_duplicate(self, key: str) -> bool:
        now = time.monotonic()
        if key in self._seen and now - self._seen[key] < self._window:
            return True
        self._seen[key] = now
        # Prune old entries
        if len(self._seen) > 10000:
            cutoff = now - self._window
            self._seen = {k: v for k, v in self._seen.items() if v > cutoff}
        return False

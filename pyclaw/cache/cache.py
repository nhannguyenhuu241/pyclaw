"""TTL cache — thread-safe in-memory cache with expiry."""
from __future__ import annotations
import time
import threading
from typing import Any, Optional


class TTLCache:
    """Thread-safe in-memory cache with TTL expiry."""

    def __init__(self, ttl: float = 300.0, max_size: int = 10000) -> None:
        self._ttl = ttl
        self._max = max_size
        self._data: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expires = entry
            if time.monotonic() > expires:
                del self._data[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl: float = None) -> None:
        ttl = ttl or self._ttl
        with self._lock:
            if len(self._data) >= self._max:
                self._evict_one()
            self._data[key] = (value, time.monotonic() + ttl)

    def delete(self, key: str) -> bool:
        with self._lock:
            return bool(self._data.pop(key, None))

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def size(self) -> int:
        return len(self._data)

    def _evict_one(self) -> None:
        now = time.monotonic()
        # Remove oldest expired first
        for k, (_, exp) in list(self._data.items()):
            if exp < now:
                del self._data[k]
                return
        # Remove first entry if none expired
        if self._data:
            del self._data[next(iter(self._data))]

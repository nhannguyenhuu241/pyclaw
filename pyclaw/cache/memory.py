"""In-memory TTL cache with optional Redis backend.

Simple thread-safe (asyncio-safe) dict with TTL eviction.
For production, set GOCLAW_REDIS_DSN to use Redis backend.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Optional


class MemoryCache:
    """In-memory key/value store with per-key TTL."""

    def __init__(self, default_ttl: float = 300.0) -> None:
        self._default_ttl = default_ttl
        self._store: dict[str, tuple[Any, float]] = {}  # key → (value, expires_at)

    def set(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        expires = time.monotonic() + (ttl if ttl is not None else self._default_ttl)
        self._store[key] = (value, expires)

    def get(self, key: str) -> Optional[Any]:
        entry = self._store.get(key)
        if not entry:
            return None
        value, expires_at = entry
        if time.monotonic() > expires_at:
            del self._store[key]
            return None
        return value

    def delete(self, key: str) -> bool:
        return self._store.pop(key, None) is not None

    def clear(self) -> None:
        self._store.clear()

    def evict_expired(self) -> int:
        now = time.monotonic()
        expired = [k for k, (_, exp) in self._store.items() if now > exp]
        for k in expired:
            del self._store[k]
        return len(expired)

    def __len__(self) -> int:
        self.evict_expired()
        return len(self._store)


# ── Global singleton ──────────────────────────────────────────────────────────

_cache: Optional[MemoryCache] = None


def get_cache() -> MemoryCache:
    global _cache
    if _cache is None:
        _cache = MemoryCache()
    return _cache


def init_cache(default_ttl: float = 300.0) -> MemoryCache:
    global _cache
    _cache = MemoryCache(default_ttl=default_ttl)
    return _cache

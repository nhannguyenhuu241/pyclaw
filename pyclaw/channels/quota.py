"""Per-user/group request quota checker.

Mirrors Go internal/channels/quota.go.
Nil-safe: if pool is None or config has all zeros, always allows.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.quota")


@dataclass
class QuotaConfig:
    per_hour: int = 0   # 0 = unlimited
    per_day: int = 0
    per_week: int = 0


@dataclass
class QuotaResult:
    allowed: bool
    window: str  # "hour", "day", "week" — which limit was exceeded
    used: int
    limit: int


@dataclass
class _CacheEntry:
    hour_count: int
    day_count: int
    week_count: int
    expires_at: float


class QuotaChecker:
    """Per-user quota enforcement with in-memory TTL cache (60s).

    Nil-safe: if config has all zeros, always allows.
    """

    def __init__(
        self,
        pool,
        config: QuotaConfig,
        cache_ttl: float = 60.0,
    ) -> None:
        self._pool = pool
        self._config = config
        self._cache_ttl = cache_ttl
        # user_id → _CacheEntry
        self._cache: dict[str, _CacheEntry] = {}
        self._lock = asyncio.Lock()

    async def check(
        self,
        user_id: str,
        tenant_id,
        channel_name: str = "",
    ) -> QuotaResult:
        """Check whether the user is within quota limits."""
        cfg = self._config

        # If all limits are zero, always allow
        if cfg.per_hour == 0 and cfg.per_day == 0 and cfg.per_week == 0:
            return QuotaResult(allowed=True, window="", used=0, limit=0)

        # Pool-less mode: allow
        if self._pool is None:
            return QuotaResult(allowed=True, window="", used=0, limit=0)

        now = time.time()

        async with self._lock:
            entry = self._cache.get(user_id)
            if entry is None or entry.expires_at <= now:
                entry = await self._fetch_counts(user_id, tenant_id)
                entry.expires_at = now + self._cache_ttl
                self._cache[user_id] = entry

        # Check limits in ascending window size
        if cfg.per_hour > 0 and entry.hour_count >= cfg.per_hour:
            return QuotaResult(
                allowed=False,
                window="hour",
                used=entry.hour_count,
                limit=cfg.per_hour,
            )
        if cfg.per_day > 0 and entry.day_count >= cfg.per_day:
            return QuotaResult(
                allowed=False,
                window="day",
                used=entry.day_count,
                limit=cfg.per_day,
            )
        if cfg.per_week > 0 and entry.week_count >= cfg.per_week:
            return QuotaResult(
                allowed=False,
                window="week",
                used=entry.week_count,
                limit=cfg.per_week,
            )

        return QuotaResult(allowed=True, window="", used=entry.hour_count, limit=cfg.per_hour)

    async def _fetch_counts(self, user_id: str, tenant_id) -> _CacheEntry:
        """Query traces table for per-window request counts."""
        try:
            hour_count = await self._count(user_id, tenant_id, "1 hour")
            day_count = await self._count(user_id, tenant_id, "1 day")
            week_count = await self._count(user_id, tenant_id, "7 days")
            return _CacheEntry(
                hour_count=hour_count,
                day_count=day_count,
                week_count=week_count,
                expires_at=0.0,
            )
        except Exception as exc:
            logger.warning("quota.fetch_error", user_id=user_id, error=str(exc))
            return _CacheEntry(hour_count=0, day_count=0, week_count=0, expires_at=0.0)

    async def _count(self, user_id: str, tenant_id, interval: str) -> int:
        """Count traces rows for user within the given interval."""
        # Build the query with a safe interval string (not user-controlled)
        sql = (
            f"SELECT COUNT(*) FROM traces "
            f"WHERE user_id = $1 AND tenant_id = $2 "
            f"AND created_at >= NOW() - INTERVAL '{interval}'"
        )
        try:
            row = await self._pool.fetchrow(sql, user_id, tenant_id)
            if row:
                return int(row[0])
        except Exception as exc:
            logger.warning("quota.count_error", interval=interval, error=str(exc))
        return 0

    def invalidate(self, user_id: str) -> None:
        """Remove cached quota entry for a user."""
        self._cache.pop(user_id, None)

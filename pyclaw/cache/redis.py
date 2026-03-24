"""Redis cache — optional Redis-backed cache (mirrors Go internal/cache/redis.go)."""
from __future__ import annotations
import logging
from typing import Optional

logger = logging.getLogger("pyclaw.cache.redis")


class RedisCache:
    """Redis-backed cache. Falls back gracefully if Redis not configured."""

    def __init__(self, dsn: str = "") -> None:
        self._dsn = dsn
        self._client = None
        if dsn:
            self._connect()

    def _connect(self) -> None:
        try:
            import redis.asyncio as aioredis
            self._client = aioredis.from_url(self._dsn)
        except ImportError:
            logger.warning("redis not installed: pip install redis[asyncio]")

    async def get(self, key: str) -> Optional[str]:
        if not self._client:
            return None
        try:
            val = await self._client.get(key)
            return val.decode() if val else None
        except Exception as exc:
            logger.debug("redis.get error: %s", exc)
            return None

    async def set(self, key: str, value: str, ttl: int = 300) -> bool:
        if not self._client:
            return False
        try:
            await self._client.setex(key, ttl, value)
            return True
        except Exception as exc:
            logger.debug("redis.set error: %s", exc)
            return False

    async def delete(self, key: str) -> bool:
        if not self._client:
            return False
        try:
            await self._client.delete(key)
            return True
        except Exception:
            return False

    def is_available(self) -> bool:
        return self._client is not None


__all__ = ["RedisCache"]

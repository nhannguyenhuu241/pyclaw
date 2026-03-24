"""Cron scheduler state store — distributed lock helpers.

Mirrors Go internal/store/pg/cron_scheduler.go.
Table: scheduler_locks  (created lazily via UPSERT; no migration required
for smoke tests — real deployments provide the table via migrations).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.cron_scheduler")

_UPSERT_LOCK = """
INSERT INTO scheduler_locks (node_id, expires_at)
VALUES ($1, $2)
ON CONFLICT (node_id) DO UPDATE
    SET expires_at = EXCLUDED.expires_at
    WHERE scheduler_locks.expires_at < NOW()
RETURNING node_id
"""

_RELEASE_LOCK = """
DELETE FROM scheduler_locks WHERE node_id = $1
"""

_HEARTBEAT = """
UPDATE scheduler_locks
SET expires_at = $2
WHERE node_id = $1
"""


class CronSchedulerMixin:
    """Mix into a PG store class that has self._pool (asyncpg.Pool).

    Provides distributed cron-scheduler lock primitives.
    """

    async def acquire_scheduler_lock(
        self,
        node_id: str,
        ttl_seconds: int = 60,
    ) -> bool:
        """Try to acquire the distributed cron scheduler lock.

        Uses scheduler_locks table with an expiry-based ownership model.
        Returns True if this node now holds the lock.
        """
        expires_at = datetime.now(tz=timezone.utc) + timedelta(seconds=ttl_seconds)
        try:
            row = await self._pool.fetchrow(_UPSERT_LOCK, node_id, expires_at)
            acquired = row is not None
            logger.debug(
                "scheduler_lock.acquire",
                node_id=node_id,
                acquired=acquired,
            )
            return acquired
        except Exception as exc:
            logger.warning("scheduler_lock.acquire_failed", node_id=node_id, error=str(exc))
            return False

    async def release_scheduler_lock(self, node_id: str) -> None:
        """Release the scheduler lock held by this node."""
        try:
            await self._pool.execute(_RELEASE_LOCK, node_id)
            logger.debug("scheduler_lock.released", node_id=node_id)
        except Exception as exc:
            logger.warning("scheduler_lock.release_failed", node_id=node_id, error=str(exc))

    async def heartbeat(self, node_id: str, ttl_seconds: int = 60) -> None:
        """Extend the scheduler lock TTL (keep-alive ping)."""
        expires_at = datetime.now(tz=timezone.utc) + timedelta(seconds=ttl_seconds)
        try:
            await self._pool.execute(_HEARTBEAT, node_id, expires_at)
            logger.debug("scheduler_lock.heartbeat", node_id=node_id)
        except Exception as exc:
            logger.warning("scheduler_lock.heartbeat_failed", node_id=node_id, error=str(exc))

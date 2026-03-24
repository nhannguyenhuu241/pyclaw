"""Cron scheduler scan operations.

Mirrors Go internal/store/pg/cron_scan.go.
Mix into PGCronStore for scheduler-side operations.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.cron_scan")


def _row_to_dict(row: Any) -> dict:
    return dict(row)


class CronScanMixin:
    """Methods to mix into PGCronStore for cron scheduler operations.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def scan_due_jobs(self, tenant_id: UUID, limit: int = 100) -> list[dict]:
        """SELECT enabled jobs WHERE next_run <= NOW() ORDER BY next_run ASC."""
        rows = await self._pool.fetch(
            """
            SELECT id, tenant_id, name, schedule, prompt, agent_id,
                   channel, chat_id, user_id, timezone,
                   next_run_at, last_run_at, last_status,
                   locked_until, enabled, settings, created_at, updated_at
            FROM cron_jobs
            WHERE tenant_id = $1
              AND enabled = true
              AND next_run_at <= now()
              AND (locked_until IS NULL OR locked_until < now())
            ORDER BY next_run_at ASC
            LIMIT $2
            """,
            tenant_id,
            limit,
        )
        return [_row_to_dict(r) for r in rows]

    async def mark_job_locked(self, job_id: UUID, lock_until) -> bool:
        """UPDATE cron_jobs SET locked_until=$2 WHERE id=$1 AND lock not held.

        Returns True if lock acquired (rowcount > 0).
        """
        result = await self._pool.execute(
            """
            UPDATE cron_jobs
            SET locked_until = $2
            WHERE id = $1
              AND (locked_until IS NULL OR locked_until < now())
            """,
            job_id,
            lock_until,
        )
        # asyncpg returns "UPDATE N" string
        try:
            count = int(result.split()[-1])
        except (IndexError, ValueError):
            count = 0
        return count > 0

    async def release_job_lock(self, job_id: UUID) -> None:
        """UPDATE cron_jobs SET locked_until=NULL WHERE id=$1."""
        await self._pool.execute(
            "UPDATE cron_jobs SET locked_until = NULL WHERE id = $1",
            job_id,
        )

    async def scan_all_tenants(self) -> list[dict]:
        """Cross-tenant: SELECT enabled jobs due for all tenants."""
        rows = await self._pool.fetch(
            """
            SELECT id, tenant_id, name, schedule, prompt, agent_id,
                   channel, chat_id, user_id, timezone,
                   next_run_at, last_run_at, last_status,
                   locked_until, enabled, settings, created_at, updated_at
            FROM cron_jobs
            WHERE enabled = true
              AND next_run_at <= now()
              AND (locked_until IS NULL OR locked_until < now())
            ORDER BY next_run_at ASC
            """
        )
        return [_row_to_dict(r) for r in rows]

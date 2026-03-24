"""Cron execution tracking.

Mirrors Go internal/store/pg/cron_exec.go.
Mix into PGCronStore for run log management.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.cron_exec")


def _row_to_dict(row: Any) -> dict:
    return dict(row)


class CronExecMixin:
    """Methods to mix into PGCronStore for cron execution tracking.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def log_run(
        self,
        job_id: UUID,
        tenant_id: UUID,
        status: str,
        error: str = "",
        summary: str = "",
        duration_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        """INSERT INTO cron_run_logs."""
        await self._pool.execute(
            """
            INSERT INTO cron_run_logs
                (job_id, tenant_id, status, error, summary,
                 duration_ms, input_tokens, output_tokens, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, now())
            """,
            job_id,
            tenant_id,
            status,
            error,
            summary,
            duration_ms,
            input_tokens,
            output_tokens,
        )

    async def get_run_log(
        self,
        job_id: UUID,
        tenant_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """SELECT from cron_run_logs with total count.

        Returns (rows, total_count).
        """
        rows = await self._pool.fetch(
            """
            SELECT id, job_id, tenant_id, status, error, summary,
                   duration_ms, input_tokens, output_tokens, created_at
            FROM cron_run_logs
            WHERE job_id = $1 AND tenant_id = $2
            ORDER BY created_at DESC
            LIMIT $3 OFFSET $4
            """,
            job_id,
            tenant_id,
            limit,
            offset,
        )
        total_row = await self._pool.fetchrow(
            "SELECT COUNT(*) AS cnt FROM cron_run_logs WHERE job_id = $1 AND tenant_id = $2",
            job_id,
            tenant_id,
        )
        total = int(total_row["cnt"]) if total_row else 0
        return [_row_to_dict(r) for r in rows], total

    async def update_job_status(
        self,
        job_id: UUID,
        tenant_id: UUID,
        last_status: str,
        last_run_at=None,
    ) -> None:
        """UPDATE cron_jobs SET last_status, last_run_at."""
        from datetime import datetime, timezone

        run_at = last_run_at if last_run_at is not None else datetime.now(timezone.utc)
        await self._pool.execute(
            """
            UPDATE cron_jobs
            SET last_status = $3, last_run_at = $4, updated_at = now()
            WHERE id = $1 AND tenant_id = $2
            """,
            job_id,
            tenant_id,
            last_status,
            run_at,
        )

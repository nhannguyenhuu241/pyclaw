"""Cron store additional operations — exec, scan, scheduler, update.

Mirrors Go's internal/store/pg/cron_exec.go + cron_scan.go + cron_update.go.
Extends the existing PGCronStore in pyclaw/store/pg/cron.py.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.pg.cron import PGCronStore, CronJob, _SELECT_COLS, _row_to_cron
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.cron_full")


class PGCronStoreExtended(PGCronStore):
    """Extended cron store with execution tracking and scheduling operations."""

    # ── Execution log ─────────────────────────────────────────────────────────

    async def log_execution(
        self,
        job_id: UUID,
        run_id: str,
        status: str,
        error: str = "",
        duration_ms: int = 0,
    ) -> None:
        """Insert cron execution log entry."""
        now = datetime.now(timezone.utc)
        try:
            await self._pool.execute(
                """
                INSERT INTO cron_run_logs
                    (id, cron_job_id, run_id, status, error, fired_at, finished_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT DO NOTHING
                """,
                uuid.uuid4(), job_id, run_id, status, error or "", now,
                now + timedelta(milliseconds=duration_ms),
            )
        except Exception as exc:
            logger.debug("cron_full.log_failed", error=str(exc))

    async def list_run_logs(
        self,
        job_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """List execution history for a cron job."""
        try:
            rows = await self._pool.fetch(
                """
                SELECT id, cron_job_id, run_id, status, error, fired_at, finished_at
                FROM cron_run_logs
                WHERE cron_job_id = $1
                ORDER BY fired_at DESC
                LIMIT $2 OFFSET $3
                """,
                job_id, limit, offset,
            )
            return [dict(r) for r in rows]
        except Exception as exc:
            logger.debug("cron_full.list_logs_failed", error=str(exc))
            return []

    # ── Scheduler operations ──────────────────────────────────────────────────

    async def reschedule(self, job_id: UUID, schedule: str) -> None:
        """Update schedule and recompute next_run_at."""
        from pyclaw.cron.service import _compute_next_run
        job = await self.get(job_id)
        if not job:
            return
        next_run = _compute_next_run(schedule, job.timezone)
        await self._pool.execute(
            "UPDATE cron_jobs SET schedule = $1, next_run_at = $2, updated_at = NOW() WHERE id = $3",
            schedule, next_run, job_id,
        )

    async def pause(self, job_id: UUID) -> None:
        """Pause a job (set enabled=false, clear next_run_at)."""
        await self._pool.execute(
            "UPDATE cron_jobs SET enabled = false, next_run_at = NULL, updated_at = NOW() WHERE id = $1",
            job_id,
        )

    async def resume(self, job_id: UUID) -> None:
        """Resume a paused job (set enabled=true, recompute next_run_at)."""
        job = await self.get(job_id)
        if not job:
            return
        from pyclaw.cron.service import _compute_next_run
        next_run = _compute_next_run(job.schedule, job.timezone)
        await self._pool.execute(
            "UPDATE cron_jobs SET enabled = true, next_run_at = $1, updated_at = NOW() WHERE id = $2",
            next_run, job_id,
        )

    async def list_all_enabled(self) -> list[CronJob]:
        """List all enabled cron jobs across all agents/owners."""
        rows = await self._pool.fetch(
            f"""
            SELECT {_SELECT_COLS} FROM cron_jobs
            WHERE enabled = true
            ORDER BY agent_id, created_at ASC
            """,
        )
        return [_row_to_cron(r) for r in rows]

    async def count_due(self) -> int:
        """Count jobs that are due to run now."""
        now = datetime.now(timezone.utc)
        count = await self._pool.fetchval(
            "SELECT COUNT(*) FROM cron_jobs WHERE enabled = true AND next_run_at IS NOT NULL AND next_run_at <= $1",
            now,
        )
        return count or 0

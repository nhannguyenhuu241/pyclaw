"""Cron update operations — next-run bumping, enable/disable, metadata."""
from __future__ import annotations

import json

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.cron_update")

_ALLOWED_JOB_FIELDS = {"name", "prompt", "schedule", "enabled"}


class CronUpdateMixin:
    """Mixin for cron job update operations (separate from CRUD)."""

    async def bump_next_run(
        self,
        job_id,
        schedule: str,
        tenant_id,
    ) -> None:
        """Compute and update next_run from schedule using croniter."""
        from datetime import datetime, timezone

        try:
            from croniter import croniter  # type: ignore[import-untyped]

            now = datetime.now(tz=timezone.utc)
            cron = croniter(schedule, now)
            next_run: datetime = cron.get_next(datetime)
        except Exception as exc:
            logger.warning("croniter failed, skipping bump_next_run", exc_info=exc)
            return

        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                """
                UPDATE cron_jobs
                SET next_run = $1
                WHERE id = $2
                  AND tenant_id = $3
                """,
                next_run,
                str(job_id),
                str(tenant_id),
            )

    async def set_job_enabled(
        self,
        job_id,
        enabled: bool,
        tenant_id,
    ) -> bool:
        """UPDATE cron_jobs SET enabled=$1 WHERE id=$2 AND tenant_id=$3."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            result = await conn.execute(
                """
                UPDATE cron_jobs
                SET enabled = $1, updated_at = NOW()
                WHERE id = $2
                  AND tenant_id = $3
                """,
                enabled,
                str(job_id),
                str(tenant_id),
            )
            return result.endswith("1")

    async def update_job_metadata(
        self,
        job_id,
        tenant_id,
        updates: dict,
    ) -> None:
        """Update allowed job fields (allowlist: name, prompt, schedule, enabled)."""
        filtered = {k: v for k, v in updates.items() if k in _ALLOWED_JOB_FIELDS}
        if not filtered:
            return

        set_clauses = ", ".join(
            f"{key} = ${i + 3}" for i, key in enumerate(filtered.keys())
        )
        values = list(filtered.values())

        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                f"UPDATE cron_jobs SET {set_clauses}, updated_at = NOW() "  # noqa: S608
                "WHERE id = $1 AND tenant_id = $2",
                str(job_id),
                str(tenant_id),
                *values,
            )

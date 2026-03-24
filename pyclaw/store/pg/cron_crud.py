"""Cron job CRUD operations — extended mixin for PGCronStore.

Mirrors Go internal/store/pg/cron_crud.go + cron_update.go.
Provides tenant-scoped CRUD on top of the base PGCronStore.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.cron_crud")

# Allowlisted fields for UPDATE to prevent unintended column mutations
_UPDATE_ALLOWED_FIELDS = {"name", "schedule", "prompt", "enabled", "agent_id", "run_at"}


def _row_to_dict(row: Any) -> dict:
    """Convert an asyncpg Record to a plain dict with JSON fields decoded."""
    d = dict(row)
    for key in ("settings", "metadata"):
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except Exception:
                d[key] = {}
    return d


class CronCRUDMixin:
    """Methods to mix into PGCronStore for tenant-scoped full CRUD.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def create_job(self, job_data: dict, tenant_id: UUID) -> dict:
        """INSERT a new cron job and return the created row as dict.

        job_data keys: name, schedule, agent_id, prompt, enabled, channel,
                       chat_id, user_id, timezone, settings, run_at (next_run_at)
        """
        now = datetime.now(timezone.utc)
        job_id = uuid.uuid4()

        name = job_data.get("name", "")
        schedule = job_data.get("schedule", "")
        agent_id = job_data.get("agent_id")
        prompt = job_data.get("prompt", job_data.get("message", ""))
        enabled = bool(job_data.get("enabled", True))
        channel = job_data.get("channel")
        chat_id = job_data.get("chat_id")
        user_id = job_data.get("user_id")
        tz = job_data.get("timezone")
        settings = job_data.get("settings") or {}
        run_at = job_data.get("run_at", job_data.get("next_run_at"))

        await self._pool.execute(
            """
            INSERT INTO cron_jobs
                (id, agent_id, owner_id, name, schedule, enabled, message,
                 channel, chat_id, user_id, timezone, settings, next_run_at,
                 created_at, updated_at)
            VALUES
                ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb, $13, $14, $15)
            """,
            job_id,
            agent_id,
            str(tenant_id),   # owner_id = tenant_id for tenant-scoped jobs
            name,
            schedule,
            enabled,
            prompt,
            channel,
            chat_id,
            user_id,
            tz,
            json.dumps(settings),
            run_at,
            now,
            now,
        )

        row = await self._pool.fetchrow(
            "SELECT * FROM cron_jobs WHERE id = $1", job_id
        )
        return _row_to_dict(row) if row else {}

    async def update_job(self, job_id: UUID, tenant_id: UUID, updates: dict) -> bool:
        """Update allowlisted fields on a cron job scoped to tenant_id.

        Returns True if a row was updated.
        Allowlisted: name, schedule, prompt, enabled, agent_id, run_at.
        """
        filtered: dict[str, Any] = {}
        for field, value in updates.items():
            if field not in _UPDATE_ALLOWED_FIELDS:
                continue
            # Map external field names to DB column names
            if field == "prompt":
                filtered["message"] = value
            elif field == "run_at":
                filtered["next_run_at"] = value
            else:
                filtered[field] = value

        if not filtered:
            return False

        from pyclaw.store.pg.helpers import build_update_query

        # build_update_query appends updated_at and returns (sql, values) with WHERE last
        sql, values = build_update_query("cron_jobs", "id", filtered)
        # The helper appends WHERE id = $N; we also need tenant scope.
        # Re-build manually to add tenant_id condition safely.
        now = datetime.now(timezone.utc)
        set_parts: list[str] = []
        params: list[Any] = []
        idx = 1
        for col, val in filtered.items():
            set_parts.append(f"{col} = ${idx}")
            params.append(val)
            idx += 1
        set_parts.append(f"updated_at = ${idx}")
        params.append(now)
        idx += 1
        params.append(job_id)
        params.append(str(tenant_id))
        sql = (
            f"UPDATE cron_jobs SET {', '.join(set_parts)} "
            f"WHERE id = ${idx} AND owner_id = ${idx + 1}"
        )
        result = await self._pool.execute(sql, *params)
        return result == "UPDATE 1"

    async def delete_job(self, job_id: UUID, tenant_id: UUID) -> bool:
        """Delete a cron job scoped to tenant_id. Returns True on success."""
        result = await self._pool.execute(
            "DELETE FROM cron_jobs WHERE id = $1 AND owner_id = $2",
            job_id, str(tenant_id),
        )
        return result == "DELETE 1"

    async def get_job(self, job_id: UUID, tenant_id: UUID) -> Optional[dict]:
        """Fetch a single cron job by id scoped to tenant_id."""
        row = await self._pool.fetchrow(
            "SELECT * FROM cron_jobs WHERE id = $1 AND owner_id = $2",
            job_id, str(tenant_id),
        )
        return _row_to_dict(row) if row else None

    async def list_jobs(
        self,
        tenant_id: UUID,
        agent_id: str = "",
        limit: int = 100,
    ) -> list[dict]:
        """List cron jobs for a tenant, optionally filtered by agent_id."""
        if agent_id:
            rows = await self._pool.fetch(
                """
                SELECT * FROM cron_jobs
                WHERE owner_id = $1 AND agent_id = $2::uuid
                ORDER BY created_at DESC
                LIMIT $3
                """,
                str(tenant_id), agent_id, limit,
            )
        else:
            rows = await self._pool.fetch(
                """
                SELECT * FROM cron_jobs
                WHERE owner_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                str(tenant_id), limit,
            )
        return [_row_to_dict(r) for r in rows]

    async def list_due_jobs(self, tenant_id: UUID) -> list[dict]:
        """Return all enabled cron jobs whose next_run_at <= NOW() for tenant."""
        now = datetime.now(timezone.utc)
        rows = await self._pool.fetch(
            """
            SELECT * FROM cron_jobs
            WHERE enabled = true
              AND next_run_at IS NOT NULL
              AND next_run_at <= $1
              AND owner_id = $2
            ORDER BY next_run_at ASC
            """,
            now, str(tenant_id),
        )
        return [_row_to_dict(r) for r in rows]

    async def update_next_run(
        self,
        job_id: UUID,
        next_run_at: Any,
        last_run_at: Any = None,
    ) -> None:
        """Update scheduling timestamps for a cron job after execution."""
        now = datetime.now(timezone.utc)
        if last_run_at is None:
            last_run_at = now
        await self._pool.execute(
            """
            UPDATE cron_jobs
            SET last_run_at = $1, next_run_at = $2, updated_at = $3
            WHERE id = $4
            """,
            last_run_at, next_run_at, now, job_id,
        )

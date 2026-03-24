"""PostgreSQL CronStore — CRUD + scan for due jobs.

Mirrors Go's store/pg/cron_crud.go + cron_scan.go.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg


class CronJob:
    def __init__(
        self,
        id: UUID,
        agent_id: UUID,
        owner_id: str,
        name: str,
        schedule: str,
        enabled: bool,
        message: str,
        channel: Optional[str],
        chat_id: Optional[str],
        user_id: Optional[str],
        timezone: Optional[str],
        settings: dict,
        next_run_at: Optional[datetime],
        last_run_at: Optional[datetime],
        created_at: Optional[datetime],
        updated_at: Optional[datetime],
    ):
        self.id = id
        self.agent_id = agent_id
        self.owner_id = owner_id
        self.name = name
        self.schedule = schedule
        self.enabled = enabled
        self.message = message
        self.channel = channel
        self.chat_id = chat_id
        self.user_id = user_id
        self.timezone = timezone
        self.settings = settings
        self.next_run_at = next_run_at
        self.last_run_at = last_run_at
        self.created_at = created_at
        self.updated_at = updated_at


def _row_to_cron(row: asyncpg.Record) -> CronJob:
    settings = row["settings"]
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except Exception:
            settings = {}
    return CronJob(
        id=row["id"],
        agent_id=row["agent_id"],
        owner_id=row["owner_id"] or "",
        name=row["name"] or "",
        schedule=row["schedule"] or "",
        enabled=bool(row["enabled"]),
        message=row["message"] or "",
        channel=row["channel"],
        chat_id=row["chat_id"],
        user_id=row["user_id"],
        timezone=row.get("timezone"),
        settings=settings or {},
        next_run_at=row["next_run_at"],
        last_run_at=row["last_run_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


_SELECT_COLS = """
    id, agent_id, owner_id, name, schedule, enabled, message,
    channel, chat_id, user_id, settings, next_run_at, last_run_at,
    created_at, updated_at
"""


class PGCronStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list(self, agent_id: UUID, owner_id: str) -> list[CronJob]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT_COLS} FROM cron_jobs WHERE agent_id = $1 AND owner_id = $2 ORDER BY created_at DESC",
            agent_id, owner_id,
        )
        return [_row_to_cron(r) for r in rows]

    async def get(self, job_id: UUID) -> Optional[CronJob]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT_COLS} FROM cron_jobs WHERE id = $1", job_id,
        )
        return _row_to_cron(row) if row else None

    async def create(
        self,
        agent_id: UUID,
        owner_id: str,
        name: str,
        schedule: str,
        message: str,
        channel: Optional[str] = None,
        chat_id: Optional[str] = None,
        user_id: Optional[str] = None,
        tz: Optional[str] = None,
        settings: Optional[dict] = None,
        next_run_at: Optional[datetime] = None,
        enabled: bool = True,
    ) -> CronJob:
        now = datetime.now(timezone.utc)
        job_id = uuid.uuid4()
        await self._pool.execute(
            f"""
            INSERT INTO cron_jobs
                (id, agent_id, owner_id, name, schedule, enabled, message,
                 channel, chat_id, user_id, timezone, settings, next_run_at, created_at, updated_at)
            VALUES
                ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb, $13, $14, $15)
            """,
            job_id, agent_id, owner_id, name, schedule, enabled, message,
            channel, chat_id, user_id, tz,
            json.dumps(settings or {}), next_run_at, now, now,
        )
        return await self.get(job_id)

    async def update(self, job_id: UUID, updates: dict[str, Any]) -> Optional[CronJob]:
        from pyclaw.store.pg.helpers import build_update_query
        allowed = {"name", "schedule", "enabled", "message", "channel", "chat_id",
                   "user_id", "timezone", "settings", "next_run_at", "last_run_at"}
        filtered = {k: v for k, v in updates.items() if k in allowed}
        if not filtered:
            return await self.get(job_id)
        sql, values = build_update_query("cron_jobs", "id", filtered)
        values.append(job_id)
        row = await self._pool.fetchrow(sql, *values)
        return _row_to_cron(row) if row else None

    async def delete(self, job_id: UUID) -> bool:
        result = await self._pool.execute(
            "DELETE FROM cron_jobs WHERE id = $1", job_id,
        )
        return result == "DELETE 1"

    async def scan_due(self, now: Optional[datetime] = None) -> list[CronJob]:
        """Return all enabled cron jobs whose next_run_at <= now."""
        if now is None:
            now = datetime.now(timezone.utc)
        rows = await self._pool.fetch(
            f"""
            SELECT {_SELECT_COLS} FROM cron_jobs
            WHERE enabled = true
              AND next_run_at IS NOT NULL
              AND next_run_at <= $1
            ORDER BY next_run_at ASC
            """,
            now,
        )
        return [_row_to_cron(r) for r in rows]

    async def update_next_run(self, job_id: UUID, last_run_at: datetime, next_run_at: Optional[datetime]) -> None:
        await self._pool.execute(
            "UPDATE cron_jobs SET last_run_at = $1, next_run_at = $2, updated_at = $3 WHERE id = $4",
            last_run_at, next_run_at, datetime.now(timezone.utc), job_id,
        )

"""PostgreSQL HeartbeatStore — agent heartbeat config + run logs.

Mirrors Go's internal/store/pg/heartbeat.go.
Tables: agent_heartbeats, heartbeat_run_logs
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import HeartbeatData

_CACHE_TTL = 30  # seconds

_SELECT = """
    id, agent_id, enabled, interval_sec, prompt, provider_id, model,
    isolated_session, light_context, ack_max_chars, max_retries,
    active_hours_start, active_hours_end, timezone,
    channel, chat_id,
    next_run_at, last_run_at, last_status, last_error,
    run_count, suppress_count, metadata, created_at, updated_at
"""


def _row_to_hb(row: asyncpg.Record) -> HeartbeatData:
    meta = row["metadata"]
    if isinstance(meta, (bytes, bytearray)):
        meta = meta.decode()
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return HeartbeatData(
        id=row["id"],
        agent_id=row["agent_id"],
        enabled=bool(row["enabled"]),
        interval_sec=row["interval_sec"] or 3600,
        prompt=row["prompt"] or "",
        provider_id=row["provider_id"],
        model=row["model"] or "",
        isolated_session=bool(row["isolated_session"]),
        light_context=bool(row["light_context"]),
        ack_max_chars=row["ack_max_chars"] or 0,
        max_retries=row["max_retries"] or 0,
        active_hours_start=row["active_hours_start"] or 0,
        active_hours_end=row["active_hours_end"] or 24,
        timezone=row["timezone"] or "UTC",
        channel=row["channel"] or "",
        chat_id=row["chat_id"] or "",
        next_run_at=row["next_run_at"],
        last_run_at=row["last_run_at"],
        last_status=row["last_status"] or "",
        last_error=row["last_error"] or "",
        run_count=row["run_count"] or 0,
        suppress_count=row["suppress_count"] or 0,
        metadata=meta,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGHeartbeatStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._cache: list[HeartbeatData] = []
        self._cache_time: float = 0.0
        self._lock = asyncio.Lock()

    def _invalidate(self) -> None:
        self._cache_time = 0.0

    async def upsert(self, hb: HeartbeatData) -> HeartbeatData:
        meta_json = json.dumps(hb.metadata or {})
        now = datetime.now(timezone.utc)
        row = await self._pool.fetchrow(
            f"""
            INSERT INTO agent_heartbeats
                (agent_id, enabled, interval_sec, prompt, provider_id, model,
                 isolated_session, light_context, ack_max_chars, max_retries,
                 active_hours_start, active_hours_end, timezone,
                 channel, chat_id, next_run_at, metadata, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17::jsonb,$18,$18)
            ON CONFLICT (agent_id) DO UPDATE SET
                enabled = EXCLUDED.enabled,
                interval_sec = EXCLUDED.interval_sec,
                prompt = EXCLUDED.prompt,
                provider_id = EXCLUDED.provider_id,
                model = EXCLUDED.model,
                isolated_session = EXCLUDED.isolated_session,
                light_context = EXCLUDED.light_context,
                ack_max_chars = EXCLUDED.ack_max_chars,
                max_retries = EXCLUDED.max_retries,
                active_hours_start = EXCLUDED.active_hours_start,
                active_hours_end = EXCLUDED.active_hours_end,
                timezone = EXCLUDED.timezone,
                channel = EXCLUDED.channel,
                chat_id = EXCLUDED.chat_id,
                next_run_at = EXCLUDED.next_run_at,
                metadata = EXCLUDED.metadata,
                updated_at = EXCLUDED.updated_at
            RETURNING id, created_at, updated_at
            """,
            hb.agent_id, hb.enabled, hb.interval_sec, hb.prompt,
            hb.provider_id, hb.model, hb.isolated_session, hb.light_context,
            hb.ack_max_chars, hb.max_retries,
            hb.active_hours_start, hb.active_hours_end, hb.timezone,
            hb.channel, hb.chat_id, hb.next_run_at, meta_json, now,
        )
        hb.id = row["id"]
        hb.created_at = row["created_at"]
        hb.updated_at = row["updated_at"]
        self._invalidate()
        return hb

    async def get(self, agent_id: UUID) -> Optional[HeartbeatData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM agent_heartbeats WHERE agent_id = $1", agent_id,
        )
        return _row_to_hb(row) if row else None

    async def list_due(self, now: Optional[datetime] = None) -> list[HeartbeatData]:
        ts = time.monotonic()
        if ts - self._cache_time < _CACHE_TTL and self._cache:
            due_now = now or datetime.now(timezone.utc)
            return [h for h in self._cache if h.next_run_at and h.next_run_at <= due_now]

        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM agent_heartbeats WHERE enabled = true AND next_run_at IS NOT NULL",
        )
        all_hbs = [_row_to_hb(r) for r in rows]
        async with self._lock:
            self._cache = all_hbs
            self._cache_time = ts

        due_now = now or datetime.now(timezone.utc)
        return [h for h in all_hbs if h.next_run_at and h.next_run_at <= due_now]

    async def update_state(
        self,
        hb_id: UUID,
        next_run_at: Optional[datetime],
        status: str,
        error: str = "",
        run_count: int = 0,
        suppress_count: int = 0,
    ) -> None:
        await self._pool.execute(
            """UPDATE agent_heartbeats SET
               next_run_at = $2, last_run_at = NOW(), last_status = $3, last_error = $4,
               run_count = $5, suppress_count = $6, updated_at = NOW()
               WHERE id = $1""",
            hb_id, next_run_at, status, error, run_count, suppress_count,
        )
        self._invalidate()

    async def delete(self, agent_id: UUID) -> None:
        await self._pool.execute(
            "DELETE FROM agent_heartbeats WHERE agent_id = $1", agent_id,
        )
        self._invalidate()

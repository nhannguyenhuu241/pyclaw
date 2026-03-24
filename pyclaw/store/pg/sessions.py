"""PostgreSQL SessionStore — full CRUD + token operations.

Mirrors Go's internal/store/pg/sessions.go + sessions_ops.go + sessions_tokens.go.
Table: sessions
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import SessionData

_SELECT = """
    id, session_key, agent_id, user_id, messages, summary, model, provider,
    channel, input_tokens, output_tokens, compaction_count,
    memory_flush_compaction_count, memory_flush_at, label, spawned_by,
    spawn_depth, created_at, updated_at
"""


def _row_to_session(row: asyncpg.Record) -> SessionData:
    def _j(v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    return SessionData(
        id=row["id"],
        session_key=row["session_key"] or "",
        agent_id=row["agent_id"],
        user_id=row["user_id"],
        messages=_j(row["messages"]),
        summary=row["summary"],
        model=row["model"],
        provider=row["provider"],
        channel=row["channel"],
        input_tokens=row["input_tokens"] or 0,
        output_tokens=row["output_tokens"] or 0,
        compaction_count=row["compaction_count"] or 0,
        memory_flush_compaction_count=row["memory_flush_compaction_count"] or 0,
        memory_flush_at=row["memory_flush_at"] or 0,
        label=row["label"],
        spawned_by=row["spawned_by"],
        spawn_depth=row["spawn_depth"] or 0,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGSessionStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list(
        self,
        agent_id: Optional[UUID] = None,
        user_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SessionData]:
        conditions = []
        values: list[Any] = []
        idx = 1

        if agent_id is not None:
            conditions.append(f"agent_id = ${idx}")
            values.append(agent_id)
            idx += 1

        if user_id:
            conditions.append(f"user_id = ${idx}")
            values.append(user_id)
            idx += 1

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        values.extend([limit, offset])

        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM sessions {where} ORDER BY updated_at DESC LIMIT ${idx} OFFSET ${idx+1}",
            *values,
        )
        return [_row_to_session(r) for r in rows]

    async def get(self, session_key: str) -> Optional[SessionData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM sessions WHERE session_key = $1", session_key,
        )
        return _row_to_session(row) if row else None

    async def get_by_id(self, session_id: UUID) -> Optional[SessionData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM sessions WHERE id = $1", session_id,
        )
        return _row_to_session(row) if row else None

    async def create(self, session: SessionData) -> SessionData:
        if not session.id:
            session.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        messages_json = json.dumps(session.messages) if session.messages else "[]"
        await self._pool.execute(
            """
            INSERT INTO sessions
                (id, session_key, agent_id, user_id, messages, summary, model, provider,
                 channel, input_tokens, output_tokens, compaction_count,
                 memory_flush_compaction_count, memory_flush_at, label, spawned_by,
                 spawn_depth, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5::jsonb,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19)
            ON CONFLICT (session_key) DO NOTHING
            """,
            session.id, session.session_key, session.agent_id, session.user_id,
            messages_json, session.summary, session.model, session.provider,
            session.channel, session.input_tokens or 0, session.output_tokens or 0,
            session.compaction_count or 0, session.memory_flush_compaction_count or 0,
            session.memory_flush_at or 0, session.label, session.spawned_by,
            session.spawn_depth or 0, now, now,
        )
        session.created_at = now
        session.updated_at = now
        return session

    async def update(self, session_key: str, updates: dict) -> Optional[SessionData]:
        from pyclaw.store.pg.helpers import build_update_query
        if "messages" in updates and not isinstance(updates["messages"], str):
            updates["messages"] = json.dumps(updates["messages"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("sessions", "session_key", updates)
        values.append(session_key)
        row = await self._pool.fetchrow(sql, *values)
        return _row_to_session(row) if row else None

    async def delete(self, session_key: str) -> bool:
        result = await self._pool.execute(
            "DELETE FROM sessions WHERE session_key = $1", session_key,
        )
        return result == "DELETE 1"

    async def reset(self, session_key: str) -> bool:
        """Clear messages and reset token counts."""
        result = await self._pool.execute(
            """UPDATE sessions SET
               messages = '[]'::jsonb, summary = NULL,
               input_tokens = 0, output_tokens = 0,
               compaction_count = 0, memory_flush_compaction_count = 0,
               updated_at = NOW()
               WHERE session_key = $1""",
            session_key,
        )
        return result == "UPDATE 1"

    async def count(
        self,
        agent_id: Optional[UUID] = None,
        user_id: Optional[str] = None,
    ) -> int:
        conditions: list[str] = []
        args: list = []
        idx = 1
        if agent_id:
            conditions.append(f"agent_id = ${idx}")
            args.append(agent_id)
            idx += 1
        if user_id:
            conditions.append(f"user_id = ${idx}")
            args.append(user_id)
            idx += 1
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        count = await self._pool.fetchval(
            f"SELECT COUNT(*) FROM sessions {where}", *args,
        )
        return count or 0

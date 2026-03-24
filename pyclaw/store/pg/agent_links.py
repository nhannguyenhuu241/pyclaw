"""PostgreSQL AgentLinkStore — agent delegation links CRUD.

Mirrors Go's internal/store/pg/agent_links.go.
Table: agent_links
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import AgentLinkData

_SELECT = """
    id, source_agent_id, target_agent_id, direction, team_id, description,
    max_concurrent, settings, status, created_by, created_at, updated_at
"""


def _row_to_link(row: asyncpg.Record) -> AgentLinkData:
    settings = row["settings"]
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except Exception:
            settings = {}
    return AgentLinkData(
        id=row["id"],
        source_agent_id=row["source_agent_id"],
        target_agent_id=row["target_agent_id"],
        direction=row["direction"] or "outbound",
        team_id=row["team_id"],
        description=row["description"] or "",
        max_concurrent=row["max_concurrent"] or 1,
        settings=settings,
        status=row["status"] or "active",
        created_by=row["created_by"] or "",
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGAgentLinkStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def create(self, link: AgentLinkData) -> AgentLinkData:
        if not link.id:
            link.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        settings_json = json.dumps(link.settings or {})
        await self._pool.execute(
            """
            INSERT INTO agent_links
                (id, source_agent_id, target_agent_id, direction, team_id, description,
                 max_concurrent, settings, status, created_by, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10,$11,$12)
            """,
            link.id, link.source_agent_id, link.target_agent_id, link.direction,
            link.team_id, link.description or None,
            link.max_concurrent or 1, settings_json, link.status or "active",
            link.created_by or "", now, now,
        )
        link.created_at = now
        link.updated_at = now
        return link

    async def get(self, link_id: UUID) -> Optional[AgentLinkData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM agent_links WHERE id = $1", link_id,
        )
        return _row_to_link(row) if row else None

    async def update(self, link_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "settings" in updates and isinstance(updates["settings"], dict):
            updates["settings"] = json.dumps(updates["settings"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("agent_links", "id", updates)
        values.append(link_id)
        await self._pool.execute(sql, *values)

    async def delete(self, link_id: UUID) -> None:
        await self._pool.execute("DELETE FROM agent_links WHERE id = $1", link_id)

    async def list_from(self, agent_id: UUID) -> list[AgentLinkData]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM agent_links WHERE source_agent_id = $1 ORDER BY created_at",
            agent_id,
        )
        return [_row_to_link(r) for r in rows]

    async def list_to(self, agent_id: UUID) -> list[AgentLinkData]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM agent_links WHERE target_agent_id = $1 ORDER BY created_at",
            agent_id,
        )
        return [_row_to_link(r) for r in rows]

    async def can_delegate(self, from_id: UUID, to_id: UUID) -> bool:
        exists = await self._pool.fetchval(
            """SELECT EXISTS(
                SELECT 1 FROM agent_links WHERE status = 'active' AND (
                    (source_agent_id = $1 AND target_agent_id = $2
                     AND direction IN ('outbound', 'bidirectional'))
                    OR
                    (source_agent_id = $2 AND target_agent_id = $1
                     AND direction IN ('inbound', 'bidirectional'))
                )
            )""",
            from_id, to_id,
        )
        return bool(exists)

    async def delegate_targets(self, from_id: UUID) -> list[AgentLinkData]:
        rows = await self._pool.fetch(
            f"""SELECT {_SELECT} FROM agent_links
                WHERE status = 'active' AND (
                    (source_agent_id = $1 AND direction IN ('outbound', 'bidirectional'))
                    OR
                    (target_agent_id = $1 AND direction IN ('inbound', 'bidirectional'))
                )
                ORDER BY created_at""",
            from_id,
        )
        return [_row_to_link(r) for r in rows]

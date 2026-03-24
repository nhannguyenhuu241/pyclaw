"""PostgreSQL TeamStore — team CRUD + task management.

Mirrors Go's internal/store/pg/teams.go + teams_tasks*.go.
Tables: agent_teams, agent_team_tasks
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import TeamData, TeamTaskData

_TEAM_SELECT = "id, name, lead_agent_id, description, status, settings, created_by, created_at, updated_at, tenant_id"
_TASK_SELECT = """
    id, team_id, title, description, status, priority,
    assigned_agent_id, parent_task_id, result, error,
    metadata, created_by, started_at, completed_at, created_at, updated_at
"""


def _row_to_team(row: asyncpg.Record) -> TeamData:
    settings = row["settings"]
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except Exception:
            settings = {}
    return TeamData(
        id=row["id"],
        name=row["name"] or "",
        description=row["description"] or "",
        lead_agent_id=row["lead_agent_id"],
        status=row["status"] or "active",
        settings=settings,
        created_by=row["created_by"] or "",
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_task(row: asyncpg.Record) -> TeamTaskData:
    meta = row["metadata"]
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return TeamTaskData(
        id=row["id"],
        team_id=row["team_id"],
        title=row["title"] or "",
        description=row["description"] or "",
        status=row["status"] or "pending",
        priority=row["priority"] or 0,
        assigned_agent_id=row["assigned_agent_id"],
        parent_task_id=row["parent_task_id"],
        result=row["result"],
        error=row["error"],
        metadata=meta,
        created_by=row["created_by"] or "",
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGTeamStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ── Team CRUD ─────────────────────────────────────────────────────────────

    async def create(self, team: TeamData) -> TeamData:
        if not team.id:
            team.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        settings_json = json.dumps(team.settings or {})
        await self._pool.execute(
            """
            INSERT INTO agent_teams
                (id, name, lead_agent_id, description, status, settings,
                 created_by, created_at, updated_at, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10)
            """,
            team.id, team.name, team.lead_agent_id, team.description or "",
            team.status or "active", settings_json, team.created_by or "",
            now, now, team.tenant_id,
        )
        team.created_at = now
        team.updated_at = now
        return team

    async def get(self, team_id: UUID) -> Optional[TeamData]:
        row = await self._pool.fetchrow(
            f"SELECT {_TEAM_SELECT} FROM agent_teams WHERE id = $1", team_id,
        )
        return _row_to_team(row) if row else None

    async def list(self, tenant_id: Optional[UUID] = None) -> list[TeamData]:
        if tenant_id:
            rows = await self._pool.fetch(
                f"SELECT {_TEAM_SELECT} FROM agent_teams WHERE tenant_id = $1 ORDER BY name",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                f"SELECT {_TEAM_SELECT} FROM agent_teams ORDER BY name",
            )
        return [_row_to_team(r) for r in rows]

    async def update(self, team_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "settings" in updates and isinstance(updates["settings"], dict):
            updates["settings"] = json.dumps(updates["settings"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("agent_teams", "id", updates)
        values.append(team_id)
        await self._pool.execute(sql, *values)

    async def delete(self, team_id: UUID) -> None:
        await self._pool.execute("DELETE FROM agent_teams WHERE id = $1", team_id)

    # ── Task management ───────────────────────────────────────────────────────

    async def create_task(self, task: TeamTaskData) -> TeamTaskData:
        if not task.id:
            task.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        meta_json = json.dumps(task.metadata or {})
        await self._pool.execute(
            """
            INSERT INTO agent_team_tasks
                (id, team_id, title, description, status, priority,
                 assigned_agent_id, parent_task_id, metadata, created_by,
                 created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11,$12)
            """,
            task.id, task.team_id, task.title, task.description or "",
            task.status or "pending", task.priority or 0,
            task.assigned_agent_id, task.parent_task_id,
            meta_json, task.created_by or "", now, now,
        )
        task.created_at = now
        task.updated_at = now
        return task

    async def get_task(self, task_id: UUID) -> Optional[TeamTaskData]:
        row = await self._pool.fetchrow(
            f"SELECT {_TASK_SELECT} FROM agent_team_tasks WHERE id = $1", task_id,
        )
        return _row_to_task(row) if row else None

    async def list_tasks(self, team_id: UUID) -> list[TeamTaskData]:
        rows = await self._pool.fetch(
            f"SELECT {_TASK_SELECT} FROM agent_team_tasks WHERE team_id = $1 ORDER BY priority DESC, created_at ASC",
            team_id,
        )
        return [_row_to_task(r) for r in rows]

    async def update_task(self, task_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "metadata" in updates and isinstance(updates["metadata"], dict):
            updates["metadata"] = json.dumps(updates["metadata"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("agent_team_tasks", "id", updates)
        values.append(task_id)
        await self._pool.execute(sql, *values)

    async def transition_task(
        self, task_id: UUID, new_status: str, result: Optional[str] = None, error: Optional[str] = None,
    ) -> None:
        """Transition task to new status with optional result/error."""
        now = datetime.now(timezone.utc)
        updates: dict = {"status": new_status, "updated_at": now}
        if new_status in ("active",):
            updates["started_at"] = now
        if new_status in ("completed", "failed", "cancelled"):
            updates["completed_at"] = now
        if result is not None:
            updates["result"] = result
        if error is not None:
            updates["error"] = error
        await self.update_task(task_id, updates)

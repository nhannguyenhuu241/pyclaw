"""Team tasks PostgreSQL store — task lifecycle.

Mirrors Go internal/store/pg/teams_tasks.go (core operations only).
Table: agent_team_tasks
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.teams_tasks")

_TASK_STATUS_PENDING = "pending"
_TASK_STATUS_IN_PROGRESS = "in_progress"
_TASK_STATUS_DONE = "done"
_TASK_STATUS_CANCELLED = "cancelled"

_VALID_STATUSES = {
    _TASK_STATUS_PENDING,
    _TASK_STATUS_IN_PROGRESS,
    _TASK_STATUS_DONE,
    _TASK_STATUS_CANCELLED,
}

_TASK_SELECT = """
    id, team_id, title, description, status, priority,
    assigned_agent_id, parent_task_id, result, error,
    metadata, created_by, started_at, completed_at, created_at, updated_at, tenant_id
"""


def _row_to_dict(row: asyncpg.Record) -> dict:
    d = dict(row)
    if "metadata" in d and isinstance(d["metadata"], str):
        try:
            d["metadata"] = json.loads(d["metadata"])
        except Exception:
            d["metadata"] = {}
    return d


class PGTeamTaskStore:
    """Stores team task data in the agent_team_tasks table."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def create(self, task_data: dict, tenant_id: UUID) -> dict:
        """Create a new team task.

        task_data keys: team_id, title, description, assignee_id (assigned_agent_id),
                        created_by, priority, due_at, parent_task_id, metadata
        """
        now = datetime.now(timezone.utc)
        task_id = uuid.uuid4()

        team_id = task_data.get("team_id")
        title = task_data.get("title", "")
        description = task_data.get("description", "")
        assigned_agent_id = task_data.get("assignee_id", task_data.get("assigned_agent_id"))
        created_by = task_data.get("created_by", "")
        priority = int(task_data.get("priority", 0))
        parent_task_id = task_data.get("parent_task_id")
        metadata = task_data.get("metadata") or {}

        await self._pool.execute(
            """
            INSERT INTO agent_team_tasks
                (id, team_id, title, description, status, priority,
                 assigned_agent_id, parent_task_id, metadata,
                 created_by, created_at, updated_at, tenant_id)
            VALUES
                ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10, $11, $12, $13)
            """,
            task_id,
            team_id,
            title,
            description,
            _TASK_STATUS_PENDING,
            priority,
            assigned_agent_id,
            parent_task_id,
            json.dumps(metadata),
            created_by,
            now,
            now,
            tenant_id,
        )

        row = await self._pool.fetchrow(
            f"SELECT {_TASK_SELECT} FROM agent_team_tasks WHERE id = $1 AND tenant_id = $2",
            task_id, tenant_id,
        )
        return _row_to_dict(row) if row else {}

    async def get(self, task_id: UUID, tenant_id: UUID) -> Optional[dict]:
        """Fetch a task by id scoped to tenant_id."""
        row = await self._pool.fetchrow(
            f"SELECT {_TASK_SELECT} FROM agent_team_tasks WHERE id = $1 AND tenant_id = $2",
            task_id, tenant_id,
        )
        return _row_to_dict(row) if row else None

    async def list_for_team(
        self,
        team_id: UUID,
        tenant_id: UUID,
        status: str = "",
        limit: int = 50,
    ) -> list[dict]:
        """List tasks for a team, optionally filtered by status."""
        if status and status in _VALID_STATUSES:
            rows = await self._pool.fetch(
                f"""
                SELECT {_TASK_SELECT} FROM agent_team_tasks
                WHERE team_id = $1 AND tenant_id = $2 AND status = $3
                ORDER BY created_at DESC
                LIMIT $4
                """,
                team_id, tenant_id, status, limit,
            )
        else:
            rows = await self._pool.fetch(
                f"""
                SELECT {_TASK_SELECT} FROM agent_team_tasks
                WHERE team_id = $1 AND tenant_id = $2
                ORDER BY created_at DESC
                LIMIT $3
                """,
                team_id, tenant_id, limit,
            )
        return [_row_to_dict(r) for r in rows]

    async def update_status(
        self,
        task_id: UUID,
        tenant_id: UUID,
        status: str,
        user_id: str = "",
    ) -> bool:
        """Update the status of a task. Returns True if updated."""
        if status not in _VALID_STATUSES:
            logger.warning("teams_tasks.invalid_status", status=status, task_id=str(task_id))
            return False

        now = datetime.now(timezone.utc)
        result = await self._pool.execute(
            """
            UPDATE agent_team_tasks
            SET status = $1, updated_at = $2
            WHERE id = $3 AND tenant_id = $4
            """,
            status, now, task_id, tenant_id,
        )
        return result == "UPDATE 1"

    async def claim(self, task_id: UUID, tenant_id: UUID, agent_id: str) -> bool:
        """Atomically claim a pending task for an agent.

        Sets assigned_agent_id and status='in_progress' only when current status='pending'.
        Returns True on success.
        """
        now = datetime.now(timezone.utc)
        result = await self._pool.execute(
            """
            UPDATE agent_team_tasks
            SET assigned_agent_id = $1, status = $2, started_at = $3, updated_at = $3
            WHERE id = $4 AND tenant_id = $5 AND status = $6
            """,
            agent_id,
            _TASK_STATUS_IN_PROGRESS,
            now,
            task_id,
            tenant_id,
            _TASK_STATUS_PENDING,
        )
        return result == "UPDATE 1"

    async def complete(
        self,
        task_id: UUID,
        tenant_id: UUID,
        result: str = "",
    ) -> bool:
        """Mark a task as done with an optional result. Returns True if updated."""
        now = datetime.now(timezone.utc)
        res = await self._pool.execute(
            """
            UPDATE agent_team_tasks
            SET status = $1, result = $2, completed_at = $3, updated_at = $3
            WHERE id = $4 AND tenant_id = $5
            """,
            _TASK_STATUS_DONE, result, now, task_id, tenant_id,
        )
        return res == "UPDATE 1"

    async def cancel(
        self,
        task_id: UUID,
        tenant_id: UUID,
        reason: str = "",
    ) -> bool:
        """Cancel a task with an optional reason stored in error field. Returns True if updated."""
        now = datetime.now(timezone.utc)
        res = await self._pool.execute(
            """
            UPDATE agent_team_tasks
            SET status = $1, error = $2, updated_at = $3
            WHERE id = $4 AND tenant_id = $5
            """,
            _TASK_STATUS_CANCELLED, reason, now, task_id, tenant_id,
        )
        return res == "UPDATE 1"

    async def list_pending(
        self,
        tenant_id: UUID,
        team_id: Optional[UUID] = None,
        limit: int = 100,
    ) -> list[dict]:
        """List all pending tasks for a tenant, optionally filtered by team_id."""
        if team_id is not None:
            rows = await self._pool.fetch(
                f"""
                SELECT {_TASK_SELECT} FROM agent_team_tasks
                WHERE tenant_id = $1 AND team_id = $2 AND status = $3
                ORDER BY priority DESC, created_at ASC
                LIMIT $4
                """,
                tenant_id, team_id, _TASK_STATUS_PENDING, limit,
            )
        else:
            rows = await self._pool.fetch(
                f"""
                SELECT {_TASK_SELECT} FROM agent_team_tasks
                WHERE tenant_id = $1 AND status = $2
                ORDER BY priority DESC, created_at ASC
                LIMIT $3
                """,
                tenant_id, _TASK_STATUS_PENDING, limit,
            )
        return [_row_to_dict(r) for r in rows]

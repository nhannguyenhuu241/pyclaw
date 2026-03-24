"""Team task activity feed — per-task and per-team event log."""
from __future__ import annotations

import json

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.teams_tasks_activity")


class TaskActivityMixin:
    """Mixin for team task activity feed operations."""

    async def log_activity(
        self,
        task_id,
        tenant_id,
        actor_id: str,
        action: str,
        metadata: dict | None = None,
    ) -> None:
        """INSERT into team_task_events."""
        meta_json = json.dumps(metadata or {})
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                """
                INSERT INTO team_task_events
                    (task_id, tenant_id, actor_id, action, metadata, created_at)
                VALUES ($1, $2, $3, $4, $5::jsonb, NOW())
                """,
                str(task_id),
                str(tenant_id),
                actor_id,
                action,
                meta_json,
            )

    async def list_activity(
        self,
        task_id,
        tenant_id,
        limit: int = 50,
    ) -> list[dict]:
        """SELECT activity events for a task."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, task_id, actor_id, action, metadata, created_at
                FROM team_task_events
                WHERE task_id = $1
                  AND tenant_id = $2
                ORDER BY created_at DESC
                LIMIT $3
                """,
                str(task_id),
                str(tenant_id),
                limit,
            )
            return [dict(r) for r in rows]

    async def list_team_activity(
        self,
        team_id,
        tenant_id,
        limit: int = 100,
    ) -> list[dict]:
        """SELECT recent activity for all tasks in a team."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT e.id, e.task_id, e.actor_id, e.action, e.metadata, e.created_at
                FROM team_task_events e
                JOIN team_tasks t ON t.id = e.task_id
                WHERE t.team_id = $1
                  AND e.tenant_id = $2
                ORDER BY e.created_at DESC
                LIMIT $3
                """,
                str(team_id),
                str(tenant_id),
                limit,
            )
            return [dict(r) for r in rows]

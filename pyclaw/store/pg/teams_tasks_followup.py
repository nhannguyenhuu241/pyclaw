"""Team task follow-up — comments and review marking."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.teams_tasks_followup")


class TeamTaskFollowupMixin:
    """Mixin for team task comment and review operations."""

    async def add_followup(
        self,
        task_id,
        message: str,
        author_id: str,
        tenant_id,
    ) -> dict:
        """INSERT into team_task_comments."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                """
                INSERT INTO team_task_comments
                    (task_id, message, author_id, tenant_id, created_at)
                VALUES ($1, $2, $3, $4, NOW())
                RETURNING id, task_id, message, author_id, created_at
                """,
                str(task_id),
                message,
                author_id,
                str(tenant_id),
            )
            return dict(row) if row else {}

    async def list_followups(
        self,
        task_id,
        tenant_id,
    ) -> list[dict]:
        """SELECT comments for a task."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, task_id, message, author_id, created_at
                FROM team_task_comments
                WHERE task_id = $1
                  AND tenant_id = $2
                ORDER BY created_at ASC
                """,
                str(task_id),
                str(tenant_id),
            )
            return [dict(r) for r in rows]

    async def mark_for_review(
        self,
        task_id,
        reviewer_id: str,
        tenant_id,
    ) -> bool:
        """Set task status to 'review'."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            result = await conn.execute(
                """
                UPDATE team_tasks
                SET status = 'review', reviewer_id = $1, updated_at = NOW()
                WHERE id = $2
                  AND tenant_id = $3
                  AND status NOT IN ('done', 'cancelled')
                """,
                reviewer_id,
                str(task_id),
                str(tenant_id),
            )
            return result.endswith("1")

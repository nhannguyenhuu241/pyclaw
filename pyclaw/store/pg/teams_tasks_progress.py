"""Team task progress tracking — progress percentage and attachments."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.teams_tasks_progress")


class TaskProgressMixin:
    """Mixin for team task progress and attachment operations."""

    async def update_progress(
        self,
        task_id,
        tenant_id,
        progress: int,
        notes: str = "",
    ) -> None:
        """UPDATE team_tasks SET progress=$1 (0-100)."""
        clamped = max(0, min(100, progress))
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                """
                UPDATE team_tasks
                SET progress = $1, progress_notes = $2, updated_at = NOW()
                WHERE id = $3
                  AND tenant_id = $4
                """,
                clamped,
                notes,
                str(task_id),
                str(tenant_id),
            )

    async def add_attachment(
        self,
        task_id,
        tenant_id,
        file_name: str,
        file_url: str,
        uploaded_by: str,
    ) -> dict:
        """INSERT into team_task_attachments."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                """
                INSERT INTO team_task_attachments
                    (task_id, tenant_id, file_name, file_url, uploaded_by, created_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                RETURNING id, task_id, file_name, file_url, uploaded_by, created_at
                """,
                str(task_id),
                str(tenant_id),
                file_name,
                file_url,
                uploaded_by,
            )
            return dict(row) if row else {}

    async def list_attachments(
        self,
        task_id,
        tenant_id,
    ) -> list[dict]:
        """SELECT attachments for a task."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, task_id, file_name, file_url, uploaded_by, created_at
                FROM team_task_attachments
                WHERE task_id = $1
                  AND tenant_id = $2
                ORDER BY created_at ASC
                """,
                str(task_id),
                str(tenant_id),
            )
            return [dict(r) for r in rows]

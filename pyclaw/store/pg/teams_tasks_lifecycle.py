"""Team task lifecycle state machine."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.teams_tasks_lifecycle")

TASK_STATUS_PENDING = "pending"
TASK_STATUS_IN_PROGRESS = "in_progress"
TASK_STATUS_DONE = "done"
TASK_STATUS_CANCELLED = "cancelled"
TASK_STATUS_BLOCKED = "blocked"
TASK_STATUS_REVIEW = "review"

VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"in_progress", "cancelled"},
    "in_progress": {"done", "cancelled", "blocked", "review"},
    "blocked": {"in_progress", "cancelled"},
    "review": {"done", "in_progress"},
}


class TaskLifecycleMixin:
    """Mixin for team task lifecycle state machine operations."""

    def is_valid_transition(self, from_status: str, to_status: str) -> bool:
        """Return True if the status transition is allowed."""
        allowed = VALID_TRANSITIONS.get(from_status, set())
        return to_status in allowed

    async def transition(
        self,
        task_id,
        tenant_id,
        new_status: str,
        actor_id: str = "",
    ) -> bool:
        """Validate and apply status transition. Returns True if changed."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                "SELECT status FROM team_tasks WHERE id = $1 AND tenant_id = $2",
                str(task_id),
                str(tenant_id),
            )
            if row is None:
                logger.warning("task not found for transition", extra={"task_id": task_id})
                return False

            current_status: str = row["status"]
            if not self.is_valid_transition(current_status, new_status):
                logger.warning(
                    "invalid task transition",
                    extra={"from": current_status, "to": new_status, "task_id": task_id},
                )
                return False

            result = await conn.execute(
                """
                UPDATE team_tasks
                SET status = $1, updated_at = NOW()
                WHERE id = $2
                  AND tenant_id = $3
                  AND status = $4
                """,
                new_status,
                str(task_id),
                str(tenant_id),
                current_status,
            )
            changed = result.endswith("1")
            if changed:
                await conn.execute(
                    """
                    INSERT INTO team_task_events
                        (task_id, tenant_id, actor_id, action, metadata, created_at)
                    VALUES ($1, $2, $3, 'status_change',
                            jsonb_build_object('from', $4, 'to', $5), NOW())
                    """,
                    str(task_id),
                    str(tenant_id),
                    actor_id,
                    current_status,
                    new_status,
                )
            return changed

    async def get_task_history(
        self,
        task_id,
        tenant_id,
    ) -> list[dict]:
        """SELECT status history from team_task_events."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, actor_id, action, metadata, created_at
                FROM team_task_events
                WHERE task_id = $1
                  AND tenant_id = $2
                ORDER BY created_at ASC
                """,
                str(task_id),
                str(tenant_id),
            )
            return [dict(r) for r in rows]

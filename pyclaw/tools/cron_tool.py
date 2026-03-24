"""Cron management tool — CRUD for cron jobs via tool interface.

Mirrors Go's internal/tools/cron.go.
Actions: status, list, add, update, remove, enable, disable.
"""
from __future__ import annotations

import uuid
from typing import Any

from pyclaw.tools.registry import ToolResult

_VALID_ACTIONS = {"status", "list", "add", "update", "remove", "enable", "disable"}


class CronTool:
    """Manage scheduled cron jobs for agents."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "cron"

    def tool_description(self) -> str:
        return "Manage scheduled tasks (cron jobs). Actions: status, list, add, update, remove, enable, disable."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "enum": list(_VALID_ACTIONS),
                },
                "agent_id": {"type": "string", "description": "Agent ID (uses current agent if omitted)"},
                "job_id": {"type": "string", "description": "Cron job ID (for update/remove/enable/disable)"},
                "name": {"type": "string", "description": "Job name (for add)"},
                "schedule": {"type": "string", "description": "Cron expression, e.g. '0 9 * * 1-5'"},
                "message": {"type": "string", "description": "Message to send when job fires"},
                "channel": {"type": "string", "description": "Channel to deliver to"},
                "chat_id": {"type": "string", "description": "Chat ID for delivery"},
                "timezone": {"type": "string", "description": "Timezone, e.g. 'Asia/Ho_Chi_Minh'"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        action = str(arguments.get("action") or "")
        if action not in _VALID_ACTIONS:
            return ToolResult.error(f"invalid action. Valid: {', '.join(_VALID_ACTIONS)}")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.cron import PGCronStore
        store = PGCronStore(self._pool)
        user_id = str(context.get("user_id") or "")

        # Resolve agent_id
        agent_id_str = str(arguments.get("agent_id") or context.get("agent_id") or "")
        if agent_id_str:
            try:
                agent_id = uuid.UUID(agent_id_str)
            except ValueError:
                return ToolResult.error("invalid agent_id")
        else:
            return ToolResult.error("agent_id required (or run from an agent context)")

        if action == "status":
            jobs = await store.list(agent_id=agent_id, owner_id=user_id)
            enabled = sum(1 for j in jobs if j.enabled)
            return ToolResult.ok(f"Cron jobs for agent: {len(jobs)} total, {enabled} enabled")

        elif action == "list":
            jobs = await store.list(agent_id=agent_id, owner_id=user_id)
            if not jobs:
                return ToolResult.ok("No cron jobs configured.")
            lines = [f"Cron jobs ({len(jobs)}):"]
            for j in jobs:
                nxt = j.next_run_at.isoformat() if j.next_run_at else "not scheduled"
                lines.append(f"- {'✓' if j.enabled else '✗'} {j.name}: {j.schedule} | next: {nxt}")
            return ToolResult.ok("\n".join(lines))

        elif action == "add":
            schedule = str(arguments.get("schedule") or "")
            message = str(arguments.get("message") or "")
            name = str(arguments.get("name") or "Unnamed job")
            if not schedule or not message:
                return ToolResult.error("schedule and message required for add")
            # Validate cron expression
            try:
                from croniter import croniter  # type: ignore
                if not croniter.is_valid(schedule):
                    return ToolResult.error(f"invalid cron expression: {schedule}")
            except ImportError:
                pass
            from pyclaw.cron.service import _compute_next_run
            tz = str(arguments.get("timezone") or "")
            next_run = _compute_next_run(schedule, tz or None)
            job = await store.create(
                agent_id=agent_id,
                owner_id=user_id,
                name=name,
                schedule=schedule,
                message=message,
                channel=str(arguments.get("channel") or "") or None,
                chat_id=str(arguments.get("chat_id") or "") or None,
                tz=tz or None,
                next_run_at=next_run,
            )
            return ToolResult.ok(f"Cron job created: {job.id} — {name} ({schedule})")

        elif action == "update":
            job_id_str = str(arguments.get("job_id") or "")
            if not job_id_str:
                return ToolResult.error("job_id required for update")
            try:
                job_id = uuid.UUID(job_id_str)
            except ValueError:
                return ToolResult.error("invalid job_id")
            updates = {k: v for k, v in arguments.items() if k in ("name", "schedule", "message", "channel", "chat_id", "timezone")}
            if not updates:
                return ToolResult.error("no valid fields to update")
            await store.update(job_id, updates)
            return ToolResult.ok(f"Job {job_id_str} updated.")

        elif action == "remove":
            job_id_str = str(arguments.get("job_id") or "")
            if not job_id_str:
                return ToolResult.error("job_id required for remove")
            try:
                job_id = uuid.UUID(job_id_str)
            except ValueError:
                return ToolResult.error("invalid job_id")
            deleted = await store.delete(job_id)
            return ToolResult.ok(f"Job {'deleted' if deleted else 'not found'}: {job_id_str}")

        elif action in ("enable", "disable"):
            job_id_str = str(arguments.get("job_id") or "")
            if not job_id_str:
                return ToolResult.error("job_id required")
            try:
                job_id = uuid.UUID(job_id_str)
            except ValueError:
                return ToolResult.error("invalid job_id")
            enabled = (action == "enable")
            await store.update(job_id, {"enabled": enabled})
            return ToolResult.ok(f"Job {job_id_str} {'enabled' if enabled else 'disabled'}.")

        return ToolResult.error(f"unhandled action: {action}")

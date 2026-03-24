"""Team tasks tool — CRUD for agent team tasks.

Mirrors Go's internal/tools/team_tasks_tool.go.
Single tool with `action` dispatch: list/get/create/claim/complete/cancel/update.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from pyclaw.tools.registry import ToolResult

_VALID_ACTIONS = {
    "list", "get", "create", "claim", "complete", "cancel", "update", "search",
    # Phase 19 additions: full lifecycle
    "block", "unblock", "assign", "comment", "add_blocker", "resolve_blocker",
    "list_blockers", "progress",
}
_VALID_STATUSES = {"pending", "active", "blocked", "completed", "failed", "cancelled"}


class TeamTasksTool:
    """Manage team tasks: create, update, claim, complete, cancel."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "team_tasks"

    def tool_description(self) -> str:
        return (
            "Manage tasks within agent teams. "
            "Actions: list, get, create, claim, complete, cancel, update, search."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "enum": list(_VALID_ACTIONS),
                    "description": "Action to perform",
                },
                "team_id": {"type": "string", "description": "Team ID (required for list/create)"},
                "task_id": {"type": "string", "description": "Task ID (required for get/claim/complete/cancel/update)"},
                "title": {"type": "string", "description": "Task title (for create)"},
                "description": {"type": "string", "description": "Task description"},
                "priority": {"type": "integer", "description": "Task priority (higher = more urgent, default: 0)"},
                "status": {"type": "string", "enum": list(_VALID_STATUSES), "description": "New status (for update)"},
                "result": {"type": "string", "description": "Task result (for complete)"},
                "error": {"type": "string", "description": "Error message (for cancel/fail)"},
                "query": {"type": "string", "description": "Search query (for search action)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        action = str(arguments.get("action") or "")
        if action not in _VALID_ACTIONS:
            return ToolResult.error(f"invalid action '{action}'. Valid: {', '.join(_VALID_ACTIONS)}")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.teams import PGTeamStore
        from pyclaw.store.models import TeamTaskData
        store = PGTeamStore(self._pool)
        agent_id = str(context.get("agent_id") or "")
        user_id = str(context.get("user_id") or "")

        if action == "list":
            team_id_str = str(arguments.get("team_id") or "")
            if not team_id_str:
                return ToolResult.error("team_id required for list")
            try:
                team_id = uuid.UUID(team_id_str)
            except ValueError:
                return ToolResult.error("invalid team_id")
            tasks = await store.list_tasks(team_id)
            if not tasks:
                return ToolResult.ok("No tasks in this team.")
            lines = [f"Tasks in team {team_id_str}:"]
            for t in tasks:
                lines.append(f"- [{t.status}] {t.title} (id: {t.id}, priority: {t.priority})")
            return ToolResult.ok("\n".join(lines))

        elif action == "get":
            task_id_str = str(arguments.get("task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for get")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            return ToolResult.ok(json.dumps({
                "id": str(task.id), "title": task.title,
                "description": task.description, "status": task.status,
                "priority": task.priority, "result": task.result, "error": task.error,
            }, indent=2))

        elif action == "create":
            team_id_str = str(arguments.get("team_id") or "")
            title = str(arguments.get("title") or "")
            if not team_id_str or not title:
                return ToolResult.error("team_id and title required for create")
            try:
                team_id = uuid.UUID(team_id_str)
            except ValueError:
                return ToolResult.error("invalid team_id")
            task = TeamTaskData(
                team_id=team_id,
                title=title,
                description=str(arguments.get("description") or ""),
                priority=int(arguments.get("priority") or 0),
                created_by=user_id,
            )
            created = await store.create_task(task)
            return ToolResult.ok(f"Task created: {created.id} — {created.title}")

        elif action == "claim":
            task_id_str = str(arguments.get("task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for claim")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            await store.transition_task(task_id, "active")
            return ToolResult.ok(f"Task {task_id_str} claimed (status: active)")

        elif action == "complete":
            task_id_str = str(arguments.get("task_id") or "")
            result = str(arguments.get("result") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for complete")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            await store.transition_task(task_id, "completed", result=result)
            return ToolResult.ok(f"Task {task_id_str} completed.")

        elif action == "cancel":
            task_id_str = str(arguments.get("task_id") or "")
            error = str(arguments.get("error") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for cancel")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            await store.transition_task(task_id, "cancelled", error=error)
            return ToolResult.ok(f"Task {task_id_str} cancelled.")

        elif action == "update":
            task_id_str = str(arguments.get("task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for update")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            updates = {}
            if "title" in arguments:
                updates["title"] = arguments["title"]
            if "description" in arguments:
                updates["description"] = arguments["description"]
            if "priority" in arguments:
                updates["priority"] = int(arguments["priority"])
            if "status" in arguments and arguments["status"] in _VALID_STATUSES:
                updates["status"] = arguments["status"]
            if not updates:
                return ToolResult.error("no valid fields to update")
            await store.update_task(task_id, updates)
            return ToolResult.ok(f"Task {task_id_str} updated.")

        elif action == "search":
            team_id_str = str(arguments.get("team_id") or "")
            query = str(arguments.get("query") or "").lower()
            if not team_id_str:
                return ToolResult.error("team_id required for search")
            try:
                team_id = uuid.UUID(team_id_str)
            except ValueError:
                return ToolResult.error("invalid team_id")
            tasks = await store.list_tasks(team_id)
            if query:
                tasks = [t for t in tasks if query in t.title.lower() or query in (t.description or "").lower()]
            if not tasks:
                return ToolResult.ok("No matching tasks.")
            lines = [f"Found {len(tasks)} task(s):"]
            for t in tasks:
                lines.append(f"- [{t.status}] {t.title} (id: {t.id})")
            return ToolResult.ok("\n".join(lines))

        elif action == "assign":
            task_id_str = str(arguments.get("task_id") or "")
            agent_id_str = str(arguments.get("assigned_agent_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required for assign")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            updates = {"assigned_agent_id": uuid.UUID(agent_id_str) if agent_id_str else None}
            await store.update_task(task_id, updates)
            return ToolResult.ok(f"Task {task_id_str} assigned to {agent_id_str or 'nobody'}.")

        elif action == "comment":
            task_id_str = str(arguments.get("task_id") or "")
            comment = str(arguments.get("comment") or "")
            if not task_id_str or not comment:
                return ToolResult.error("task_id and comment required")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            # Append comment to metadata
            meta = task.metadata or {}
            comments = meta.get("comments", [])
            comments.append({"by": user_id, "text": comment})
            meta["comments"] = comments
            await store.update_task(task_id, {"metadata": json.dumps(meta)})
            return ToolResult.ok(f"Comment added to task {task_id_str}.")

        elif action == "progress":
            task_id_str = str(arguments.get("task_id") or "")
            pct = int(arguments.get("percentage") or 0)
            if not task_id_str:
                return ToolResult.error("task_id required")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            meta = task.metadata or {}
            meta["progress_pct"] = max(0, min(100, pct))
            await store.update_task(task_id, {"metadata": json.dumps(meta)})
            return ToolResult.ok(f"Task {task_id_str} progress: {pct}%")

        elif action in ("block", "add_blocker"):
            task_id_str = str(arguments.get("task_id") or "")
            blocker_id_str = str(arguments.get("blocker_task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            meta = task.metadata or {}
            blockers = meta.get("blockers", [])
            if blocker_id_str and blocker_id_str not in blockers:
                blockers.append(blocker_id_str)
            meta["blockers"] = blockers
            await store.update_task(task_id, {"status": "blocked", "metadata": json.dumps(meta)})
            return ToolResult.ok(f"Task {task_id_str} marked as blocked.")

        elif action in ("unblock", "resolve_blocker"):
            task_id_str = str(arguments.get("task_id") or "")
            blocker_id_str = str(arguments.get("blocker_task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            meta = task.metadata or {}
            if blocker_id_str:
                meta["blockers"] = [b for b in meta.get("blockers", []) if b != blocker_id_str]
            else:
                meta["blockers"] = []
            # Auto-unblock if no more blockers
            new_status = "active" if not meta["blockers"] else "blocked"
            await store.update_task(task_id, {"status": new_status, "metadata": json.dumps(meta)})
            return ToolResult.ok(f"Task {task_id_str} unblocked (status: {new_status}).")

        elif action == "list_blockers":
            task_id_str = str(arguments.get("task_id") or "")
            if not task_id_str:
                return ToolResult.error("task_id required")
            try:
                task_id = uuid.UUID(task_id_str)
            except ValueError:
                return ToolResult.error("invalid task_id")
            task = await store.get_task(task_id)
            if not task:
                return ToolResult.error(f"task not found: {task_id_str}")
            meta = task.metadata or {}
            blockers = meta.get("blockers", [])
            if not blockers:
                return ToolResult.ok(f"Task {task_id_str} has no blockers.")
            return ToolResult.ok(f"Blockers for {task_id_str}:\n" + "\n".join(f"- {b}" for b in blockers))

        return ToolResult.error(f"unhandled action: {action}")

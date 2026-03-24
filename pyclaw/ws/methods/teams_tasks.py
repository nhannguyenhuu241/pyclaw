"""teams.task.* WS RPC methods — full team task lifecycle.

Mirrors Go's internal/gateway/methods/teams_tasks.go.
Full lifecycle: list/get/create/claim/complete/fail/cancel/update/transitions.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)

_VALID_STATUSES = {"pending", "active", "blocked", "completed", "failed", "cancelled"}


def make_teams_tasks_methods(pool):
    from pyclaw.store.pg.teams import PGTeamStore
    from pyclaw.store.models import TeamTaskData

    def _store():
        return PGTeamStore(pool)

    def _p(params, key, default=""):
        return str(params.get(key) or default) if isinstance(params, dict) else default

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        team_id_str = _p(params, "teamId")
        if not team_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return

        tasks = await _store().list_tasks(team_id)
        # Optional status filter
        status_filter = _p(params, "status")
        if status_filter and status_filter in _VALID_STATUSES:
            tasks = [t for t in tasks if t.status == status_filter]

        await client.send_response(ok_response(frame.id, {
            "tasks": [t.model_dump(mode="json") for t in tasks],
            "total": len(tasks),
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = _p(params, "taskId") or _p(params, "id")
        if not task_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        task = await _store().get_task(task_id)
        if not task:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "task not found"))
            return
        await client.send_response(ok_response(frame.id, task.model_dump(mode="json")))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = _p(params, "teamId")
        title = _p(params, "title")
        if not team_id_str or not title:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and title required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return
        assigned_agent_id = None
        if params.get("assignedAgentId"):
            try:
                assigned_agent_id = uuid.UUID(str(params["assignedAgentId"]))
            except ValueError:
                pass
        task = TeamTaskData(
            team_id=team_id,
            title=title,
            description=_p(params, "description"),
            priority=int(params.get("priority") or 0),
            assigned_agent_id=assigned_agent_id,
            created_by=client.user_id,
        )
        created = await _store().create_task(task)
        await client.send_response(ok_response(frame.id, created.model_dump(mode="json")))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        task_id_str = _p(params, "taskId") or _p(params, "id")
        if not task_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        updates = {k: v for k, v in params.items() if k in ("title", "description", "priority")}
        if "status" in params and params["status"] in _VALID_STATUSES:
            updates["status"] = params["status"]
        if not updates:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "no valid updates"))
            return
        await _store().update_task(task_id, updates)
        await client.send_response(ok_response(frame.id, {"updated": True, "task_id": task_id_str}))

    async def _transition(client: WSClient, frame: RequestFrame, new_status: str,
                          result_key: str = "transitioned") -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = _p(params, "taskId") or _p(params, "id") if isinstance(params, dict) else ""
        if not task_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        result_val = _p(params, "result") if isinstance(params, dict) else ""
        error_val = _p(params, "error") if isinstance(params, dict) else ""
        await _store().transition_task(task_id, new_status, result=result_val or None, error=error_val or None)
        await client.send_response(ok_response(frame.id, {result_key: True, "status": new_status, "task_id": task_id_str}))

    return {
        "teams.task.list":     handle_list,
        "teams.task.get":      handle_get,
        "teams.task.create":   handle_create,
        "teams.task.update":   handle_update,
        "teams.task.claim":    lambda c, f: _transition(c, f, "active", "claimed"),
        "teams.task.complete": lambda c, f: _transition(c, f, "completed", "completed"),
        "teams.task.fail":     lambda c, f: _transition(c, f, "failed", "failed"),
        "teams.task.cancel":   lambda c, f: _transition(c, f, "cancelled", "cancelled"),
        "teams.task.block":    lambda c, f: _transition(c, f, "blocked", "blocked"),
    }

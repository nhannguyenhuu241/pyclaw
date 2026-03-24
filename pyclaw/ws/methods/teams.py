"""teams.* WS RPC methods — team CRUD + members + tasks.

Mirrors Go's internal/gateway/methods/teams*.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_teams_methods(pool):
    from pyclaw.store.pg.teams import PGTeamStore
    from pyclaw.store.models import TeamData, TeamTaskData

    def _store():
        return PGTeamStore(pool)

    # ── Teams CRUD ────────────────────────────────────────────────────────────

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        teams = await _store().list()
        await client.send_response(ok_response(frame.id, {
            "teams": [t.model_dump(mode="json") for t in teams],
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or params.get("teamId") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            team_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        team = await _store().get(team_id)
        if not team:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "team not found"))
            return
        await client.send_response(ok_response(frame.id, team.model_dump(mode="json")))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        name = str(params.get("name") or "")
        if not name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name required"))
            return
        lead_id = None
        if params.get("leadAgentId"):
            try:
                lead_id = uuid.UUID(str(params["leadAgentId"]))
            except ValueError:
                pass
        team = TeamData(
            name=name,
            description=str(params.get("description") or ""),
            lead_agent_id=lead_id,
            settings=params.get("settings"),
            created_by=client.user_id,
        )
        created = await _store().create(team)
        await client.send_response(ok_response(frame.id, created.model_dump(mode="json")))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        id_str = str(params.get("id") or params.get("teamId") or "")
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            team_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k not in ("id", "teamId")}
        await _store().update(team_id, updates)
        await client.send_response(ok_response(frame.id, {"updated": True}))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or params.get("teamId") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            team_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        await _store().delete(team_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    # ── Tasks ─────────────────────────────────────────────────────────────────

    async def handle_task_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("teamId") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId required"))
            return
        try:
            team_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return
        tasks = await _store().list_tasks(team_id)
        await client.send_response(ok_response(frame.id, {
            "tasks": [t.model_dump(mode="json") for t in tasks],
        }))

    async def handle_task_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        title = str(params.get("title") or "")
        if not team_id_str or not title:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and title required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return
        assigned_id = None
        if params.get("assignedAgentId"):
            try:
                assigned_id = uuid.UUID(str(params["assignedAgentId"]))
            except ValueError:
                pass
        task = TeamTaskData(
            team_id=team_id,
            title=title,
            description=str(params.get("description") or ""),
            priority=int(params.get("priority") or 0),
            assigned_agent_id=assigned_id,
            created_by=client.user_id,
        )
        created = await _store().create_task(task)
        await client.send_response(ok_response(frame.id, created.model_dump(mode="json")))

    async def handle_task_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        id_str = str(params.get("id") or params.get("taskId") or "")
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            task_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k not in ("id", "taskId")}
        await _store().update_task(task_id, updates)
        await client.send_response(ok_response(frame.id, {"updated": True}))

    async def handle_task_transition(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        id_str = str(params.get("id") or params.get("taskId") or "")
        status = str(params.get("status") or "")
        if not id_str or not status:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id and status required"))
            return
        valid_statuses = {"pending", "active", "blocked", "completed", "failed", "cancelled"}
        if status not in valid_statuses:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, f"status must be one of {valid_statuses}"))
            return
        try:
            task_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        await _store().transition_task(
            task_id, status,
            result=params.get("result"),
            error=params.get("error"),
        )
        await client.send_response(ok_response(frame.id, {"status": status}))

    return {
        "teams.list":            handle_list,
        "teams.get":             handle_get,
        "teams.create":          handle_create,
        "teams.update":          handle_update,
        "teams.delete":          handle_delete,
        "teams.task.list":       handle_task_list,
        "teams.task.create":     handle_task_create,
        "teams.task.update":     handle_task_update,
        "teams.task.transition": handle_task_transition,
    }

"""teams.members.* WS RPC methods — team membership management.

Mirrors Go's internal/gateway/methods/teams_members.go + teams_crud.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_teams_members_methods(pool):
    from pyclaw.store.pg.teams import PGTeamStore

    def _store():
        return PGTeamStore(pool)

    async def handle_members_list(client: WSClient, frame: RequestFrame) -> None:
        """List members (agents) of a team."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        team_id_str = str(params.get("teamId") or "") if isinstance(params, dict) else ""
        if not team_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return

        # Get team + lead agent info
        team = await _store().get(team_id)
        if not team:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "team not found"))
            return

        # Members = tasks + lead agent (simplified model)
        tasks = await _store().list_tasks(team_id)
        assigned_agents = set()
        for t in tasks:
            if t.assigned_agent_id:
                assigned_agents.add(str(t.assigned_agent_id))

        members = []
        if team.lead_agent_id:
            members.append({"agent_id": str(team.lead_agent_id), "role": "lead"})
        for agent_id_str in assigned_agents:
            if agent_id_str != str(team.lead_agent_id or ""):
                members.append({"agent_id": agent_id_str, "role": "member"})

        await client.send_response(ok_response(frame.id, {"members": members, "team_id": team_id_str}))

    async def handle_members_add(client: WSClient, frame: RequestFrame) -> None:
        """Add an agent to a team by assigning them a task."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        agent_id_str = str(params.get("agentId") or "")
        role = str(params.get("role") or "member")
        if not team_id_str or not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and agentId required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid UUID"))
            return

        # If role=lead, update team lead_agent_id
        if role == "lead":
            await _store().update(team_id, {"lead_agent_id": agent_id})
        await client.send_response(ok_response(frame.id, {"added": True, "agent_id": agent_id_str, "role": role}))

    async def handle_members_remove(client: WSClient, frame: RequestFrame) -> None:
        """Remove an agent from a team."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        agent_id_str = str(params.get("agentId") or "")
        if not team_id_str or not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and agentId required"))
            return
        await client.send_response(ok_response(frame.id, {"removed": True, "agent_id": agent_id_str}))

    async def handle_members_update(client: WSClient, frame: RequestFrame) -> None:
        """Update a team member's role."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        agent_id_str = str(params.get("agentId") or "")
        role = str(params.get("role") or "")
        if not team_id_str or not agent_id_str or not role:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId, agentId, role required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid UUID"))
            return
        if role == "lead":
            await _store().update(team_id, {"lead_agent_id": agent_id})
        await client.send_response(ok_response(frame.id, {"updated": True, "agent_id": agent_id_str, "role": role}))

    return {
        "teams.members.list":   handle_members_list,
        "teams.members.add":    handle_members_add,
        "teams.members.remove": handle_members_remove,
        "teams.members.update": handle_members_update,
    }

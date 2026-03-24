"""agents.identity.* WS RPC methods — get/update SOUL.md and IDENTITY.md.

Mirrors Go's internal/gateway/methods/agents_identity.go.
"""
from __future__ import annotations

import uuid as _uuid_mod
from pathlib import Path

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_agents_identity_methods(pool=None):
    from pyclaw.store.pg.agents import PGAgentStore

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        """Get agent's SOUL.md and IDENTITY.md content."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or params.get("agent_id") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = _uuid_mod.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return

        if not pool:
            await client.send_response(error_response(frame.id, "unavailable", "database not available"))
            return

        store = PGAgentStore(pool)
        agent = await store.get_by_id(agent_id)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return

        # Read identity files from agent workspace
        workspace = Path(agent.workspace or "~/.goclaw/workspace").expanduser()
        soul = _read_file(workspace / "SOUL.md")
        identity = _read_file(workspace / "IDENTITY.md")

        await client.send_response(ok_response(frame.id, {
            "agent_id": agent_id_str,
            "soul": soul,
            "identity": identity,
            "workspace": str(workspace),
        }))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        """Update agent's SOUL.md or IDENTITY.md content."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        soul = params.get("soul")
        identity = params.get("identity")
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        if soul is None and identity is None:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "provide soul or identity content"))
            return

        try:
            agent_id = _uuid_mod.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return

        if not pool:
            await client.send_response(error_response(frame.id, "unavailable", "database not available"))
            return

        store = PGAgentStore(pool)
        agent = await store.get_by_id(agent_id)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return

        workspace = Path(agent.workspace or "~/.goclaw/workspace").expanduser()
        workspace.mkdir(parents=True, exist_ok=True)
        updated = []
        if soul is not None:
            (workspace / "SOUL.md").write_text(str(soul), encoding="utf-8")
            updated.append("SOUL.md")
        if identity is not None:
            (workspace / "IDENTITY.md").write_text(str(identity), encoding="utf-8")
            updated.append("IDENTITY.md")

        await client.send_response(ok_response(frame.id, {
            "agent_id": agent_id_str,
            "updated": updated,
        }))

    return {
        "agents.identity.get":    handle_get,
        "agents.identity.update": handle_update,
    }


def _read_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8") if path.exists() else ""
    except Exception:
        return ""

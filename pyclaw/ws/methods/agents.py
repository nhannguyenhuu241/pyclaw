"""agents.* WS RPC methods — CRUD over WebSocket.

Mirrors Go's internal/gateway/methods/agents.go behavior.
Delegates to PGAgentStore.
"""
from __future__ import annotations

import re
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_NOT_FOUND, ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame,
    error_response, ok_response,
)

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,98}[a-z0-9]$|^[a-z0-9]$")


def _valid_slug(s: str) -> bool:
    return bool(_SLUG_RE.match(s)) if s else False


def make_agents_methods(pool):
    from pyclaw.store.pg.agents import PGAgentStore
    from pyclaw.store.models import AgentData

    def _store() -> PGAgentStore:
        return PGAgentStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        agents = await _store().list_accessible(client.user_id)
        await client.send_response(ok_response(frame.id, {"agents": [a.model_dump(mode="json") for a in agents]}))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params must be object"))
            return

        agent_key = params.get("agentKey") or params.get("agent_key", "")
        if not _valid_slug(agent_key):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agent_key"))
            return

        store = _store()
        if await store.get_by_key(agent_key):
            await client.send_response(error_response(frame.id, "conflict", f"agent '{agent_key}' already exists"))
            return

        agent = AgentData(
            agent_key=agent_key,
            display_name=params.get("displayName") or params.get("display_name", ""),
            provider=params.get("provider", ""),
            model=params.get("model", ""),
            owner_id=client.user_id,
            agent_type=params.get("agentType") or params.get("agent_type", "open"),
        )
        created = await store.create(agent)
        await client.send_response(ok_response(frame.id, {"agent": created.model_dump(mode="json")}))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params must be object"))
            return

        agent_key = params.get("agentId") or params.get("agentKey") or params.get("id", "")
        if not agent_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return

        store = _store()
        import uuid as _uuid
        try:
            uid = _uuid.UUID(agent_key)
            agent = await store.get_by_id(uid)
        except ValueError:
            agent = await store.get_by_key(agent_key)

        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return
        if agent.owner_id != client.user_id:
            await client.send_response(error_response(frame.id, "forbidden", "access denied"))
            return

        # Explicit allowlist — only user-editable fields
        _EDITABLE = {
            "display_name", "displayName", "provider", "model", "workspace",
            "context_window", "contextWindow", "max_tool_iterations", "maxToolIterations",
            "tools_config", "toolsConfig", "sandbox_config", "sandboxConfig",
            "memory_config", "memoryConfig", "compaction_config", "compactionConfig",
            "other_config", "otherConfig", "status",
        }
        updates = {k: v for k, v in params.items() if k in _EDITABLE}
        updated = await store.update(agent.id, updates)
        await client.send_response(ok_response(frame.id, {"agent": updated.model_dump(mode="json")}))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_key = (params.get("agentId") or params.get("id", "")) if isinstance(params, dict) else ""
        if not agent_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return

        store = _store()
        import uuid as _uuid
        try:
            uid = _uuid.UUID(agent_key)
            agent = await store.get_by_id(uid)
        except ValueError:
            agent = await store.get_by_key(agent_key)

        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return
        if agent.owner_id != client.user_id:
            await client.send_response(error_response(frame.id, "forbidden", "access denied"))
            return

        await store.delete(agent.id, client.user_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    # ── agents.files — context file management ────────────────────────────────

    async def handle_files_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        import uuid as _uuid
        try:
            agent_id = _uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        files = await PGAgentBatchStore(pool).list_context_files(agent_id)
        await client.send_response(ok_response(frame.id, {"files": files}))

    async def handle_files_put(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        file_name = str(params.get("fileName") or params.get("file_name") or "")
        content = str(params.get("content") or "")
        if not agent_id_str or not file_name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId and fileName required"))
            return
        import uuid as _uuid
        try:
            agent_id = _uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        await PGAgentBatchStore(pool).set_context_file(agent_id, file_name, content)
        await client.send_response(ok_response(frame.id, {"saved": True, "file_name": file_name}))

    async def handle_files_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        file_name = str(params.get("fileName") or "")
        if not agent_id_str or not file_name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId and fileName required"))
            return
        import uuid as _uuid
        try:
            agent_id = _uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        await PGAgentBatchStore(pool).delete_context_file(agent_id, file_name)
        await client.send_response(ok_response(frame.id, {"deleted": True, "file_name": file_name}))

    async def handle_files_get(client: WSClient, frame: RequestFrame) -> None:
        """Get single context file content by name."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        file_name = str(params.get("fileName") or "") if isinstance(params, dict) else ""
        if not agent_id_str or not file_name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId and fileName required"))
            return
        import uuid as _uuid
        try:
            agent_id = _uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        files = await PGAgentBatchStore(pool).list_context_files(agent_id)
        match = next((f for f in files if f.get("file_name") == file_name), None)
        if not match:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, f"file '{file_name}' not found"))
            return
        await client.send_response(ok_response(frame.id, match))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        """Get single agent by ID or key."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or params.get("id") or params.get("key") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        store = _store()
        import uuid as _uuid
        agent = None
        try:
            uid = _uuid.UUID(agent_id_str)
            agent = await store.get_by_id(uid)
        except ValueError:
            agent = await store.get_by_key(agent_id_str)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return
        await client.send_response(ok_response(frame.id, {"agent": agent.model_dump(mode="json")}))

    return {
        "agents.list":          handle_list,
        "agents.get":           handle_get,
        "agents.create":        handle_create,
        "agents.update":        handle_update,
        "agents.delete":        handle_delete,
        "agents.files.list":    handle_files_list,
        "agents.files.get":     handle_files_get,
        "agents.files.set":     handle_files_put,
        "agents.files.put":     handle_files_put,
        "agents.files.delete":  handle_files_delete,
    }

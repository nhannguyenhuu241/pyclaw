"""sessions.* WS RPC methods — full CRUD.

Mirrors Go's internal/gateway/methods/sessions.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def _p(frame: RequestFrame, key: str, default="") -> str:
    params = frame.params or {}
    if isinstance(params, dict):
        return str(params.get(key) or default)
    return default


def make_sessions_methods(pool):
    from pyclaw.store.pg.sessions import PGSessionStore

    def _store():
        return PGSessionStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        limit = int((params.get("limit") or 50) if isinstance(params, dict) else 50)
        offset = int((params.get("offset") or 0) if isinstance(params, dict) else 0)
        import uuid as _uuid
        agent_id_str = (params.get("agentId") or "") if isinstance(params, dict) else ""
        agent_id = None
        if agent_id_str:
            try:
                agent_id = _uuid.UUID(agent_id_str)
            except ValueError:
                pass
        sessions = await _store().list(agent_id=agent_id, user_id=client.user_id, limit=limit, offset=offset)
        await client.send_response(ok_response(frame.id, {
            "sessions": [s.model_dump(mode="json") for s in sessions],
            "total": len(sessions),
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        session_key = _p(frame, "sessionKey") or _p(frame, "session_key")
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        s = await _store().get(session_key)
        if not s:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "session not found"))
            return
        await client.send_response(ok_response(frame.id, s.model_dump(mode="json")))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        session_key = _p(frame, "sessionKey") or _p(frame, "session_key")
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        deleted = await _store().delete(session_key)
        await client.send_response(ok_response(frame.id, {"deleted": deleted}))

    async def handle_reset(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        session_key = _p(frame, "sessionKey") or _p(frame, "session_key")
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        ok = await _store().reset(session_key)
        await client.send_response(ok_response(frame.id, {"reset": ok}))

    async def handle_patch(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        session_key = str(params.get("sessionKey") or params.get("session_key") or "")
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        updates = {k: v for k, v in params.items() if k not in ("sessionKey", "session_key")}
        updated = await _store().update(session_key, updates)
        if not updated:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "session not found"))
            return
        await client.send_response(ok_response(frame.id, updated.model_dump(mode="json")))

    return {
        "sessions.list":   handle_list,
        "sessions.get":    handle_get,
        "sessions.delete": handle_delete,
        "sessions.reset":  handle_reset,
        "sessions.patch":  handle_patch,
    }

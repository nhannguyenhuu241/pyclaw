"""heartbeat.* WS RPC methods.

Mirrors Go's internal/gateway/methods/heartbeat.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_heartbeat_methods(pool):
    from pyclaw.store.pg.heartbeat import PGHeartbeatStore
    from pyclaw.store.models import HeartbeatData

    def _store():
        return PGHeartbeatStore(pool)

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        hb = await _store().get(agent_id)
        if not hb:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "heartbeat not found"))
            return
        await client.send_response(ok_response(frame.id, hb.model_dump(mode="json")))

    async def handle_upsert(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        hb = HeartbeatData(
            agent_id=agent_id,
            enabled=bool(params.get("enabled", True)),
            interval_sec=int(params.get("intervalSec") or params.get("interval_sec") or 3600),
            prompt=str(params.get("prompt") or ""),
            model=str(params.get("model") or ""),
            channel=str(params.get("channel") or ""),
            chat_id=str(params.get("chatId") or ""),
            timezone=str(params.get("timezone") or "UTC"),
            active_hours_start=int(params.get("activeHoursStart") or 0),
            active_hours_end=int(params.get("activeHoursEnd") or 24),
        )
        saved = await _store().upsert(hb)
        await client.send_response(ok_response(frame.id, saved.model_dump(mode="json")))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        await _store().delete(agent_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    return {
        "heartbeat.get":    handle_get,
        "heartbeat.upsert": handle_upsert,
        "heartbeat.delete": handle_delete,
    }

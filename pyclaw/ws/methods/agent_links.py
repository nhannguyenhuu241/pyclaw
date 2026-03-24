"""agent_links.* WS RPC methods.

Mirrors Go's internal/gateway/methods/agent_links.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_agent_links_methods(pool):
    from pyclaw.store.pg.agent_links import PGAgentLinkStore
    from pyclaw.store.models import AgentLinkData

    def _store():
        return PGAgentLinkStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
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
        direction = str(params.get("direction") or "from") if isinstance(params, dict) else "from"
        if direction == "to":
            links = await _store().list_to(agent_id)
        else:
            links = await _store().list_from(agent_id)
        await client.send_response(ok_response(frame.id, {
            "links": [l.model_dump(mode="json") for l in links],
        }))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        src_str = str(params.get("sourceAgentId") or "")
        tgt_str = str(params.get("targetAgentId") or "")
        if not src_str or not tgt_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sourceAgentId and targetAgentId required"))
            return
        try:
            src_id = uuid.UUID(src_str)
            tgt_id = uuid.UUID(tgt_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agent IDs"))
            return
        link = AgentLinkData(
            source_agent_id=src_id,
            target_agent_id=tgt_id,
            direction=str(params.get("direction") or "outbound"),
            description=str(params.get("description") or ""),
            max_concurrent=int(params.get("maxConcurrent") or 1),
            status="active",
            created_by=client.user_id,
        )
        created = await _store().create(link)
        await client.send_response(ok_response(frame.id, created.model_dump(mode="json")))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        id_str = str(params.get("id") or "")
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            link_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k != "id"}
        await _store().update(link_id, updates)
        await client.send_response(ok_response(frame.id, {"updated": True}))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            link_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        await _store().delete(link_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    return {
        "agent_links.list":   handle_list,
        "agent_links.create": handle_create,
        "agent_links.update": handle_update,
        "agent_links.delete": handle_delete,
    }

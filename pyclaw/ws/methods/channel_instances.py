"""channel_instances.* WS RPC methods.

Mirrors Go's internal/gateway/methods/channel_instances.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_channel_instances_methods(pool, encryption_key: str = ""):
    from pyclaw.store.pg.channel_instances import PGChannelInstanceStore
    from pyclaw.store.models import ChannelInstanceData

    def _store():
        return PGChannelInstanceStore(pool, encryption_key)

    def _inst_dict(inst) -> dict:
        d = inst.model_dump(mode="json") if hasattr(inst, "model_dump") else {}
        # Strip credentials from response (security)
        d.pop("credentials", None)
        return d

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        instances = await _store().list_all()
        await client.send_response(ok_response(frame.id, {
            "instances": [_inst_dict(i) for i in instances],
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or params.get("name") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id or name required"))
            return
        store = _store()
        instance = None
        try:
            inst_id = uuid.UUID(id_str)
            instance = await store.get(inst_id)
        except ValueError:
            instance = await store.get_by_name(id_str)
        if not instance:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "instance not found"))
            return
        await client.send_response(ok_response(frame.id, _inst_dict(instance)))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        name = str(params.get("name") or "")
        channel_type = str(params.get("channelType") or params.get("channel_type") or "")
        if not name or not channel_type:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name and channelType required"))
            return
        agent_id = None
        if params.get("agentId"):
            try:
                agent_id = uuid.UUID(str(params["agentId"]))
            except ValueError:
                pass
        instance = ChannelInstanceData(
            name=name,
            display_name=str(params.get("displayName") or ""),
            channel_type=channel_type,
            agent_id=agent_id,
            credentials=params.get("credentials"),
            config=params.get("config"),
            enabled=bool(params.get("enabled", True)),
            created_by=client.user_id,
        )
        await _store().create(instance)
        await client.send_response(ok_response(frame.id, _inst_dict(instance)))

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
            inst_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k != "id"}
        await _store().update(inst_id, updates)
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
            inst_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        await _store().delete(inst_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    return {
        "channel_instances.list":   handle_list,
        "channel_instances.get":    handle_get,
        "channel_instances.create": handle_create,
        "channel_instances.update": handle_update,
        "channel_instances.delete": handle_delete,
    }

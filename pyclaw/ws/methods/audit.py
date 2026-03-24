"""audit.* WS RPC methods.

Mirrors Go's internal/gateway/methods/audit.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_UNAUTHORIZED, RequestFrame, error_response, ok_response,
)


def make_audit_methods(pool):
    from pyclaw.store.pg.activity import PGActivityStore

    def _store():
        return PGActivityStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            params = {}
        limit = int(params.get("limit") or 50)
        offset = int(params.get("offset") or 0)
        actor_type = str(params.get("actorType") or "")
        actor_id = str(params.get("actorId") or "")
        action = str(params.get("action") or "")
        entity_type = str(params.get("entityType") or "")
        entity_id = str(params.get("entityId") or "")
        logs = await _store().list(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            limit=limit,
            offset=offset,
        )
        await client.send_response(ok_response(frame.id, {
            "logs": [l.model_dump(mode="json") for l in logs],
        }))

    return {
        "audit.list": handle_list,
    }

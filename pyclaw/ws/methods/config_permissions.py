"""config.permissions.* WS RPC methods.

Mirrors Go's internal/gateway/methods/config_permissions.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_config_permissions_methods(pool=None):
    from pyclaw.store.pg.config_permissions import PGConfigPermissionStore

    def _store():
        return PGConfigPermissionStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        subject = str(params.get("subject") or "") if isinstance(params, dict) else ""
        perms = await _store().list(subject=subject)
        await client.send_response(ok_response(frame.id, {
            "permissions": [p.model_dump(mode="json") for p in perms],
        }))

    async def handle_grant(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        subject = str(params.get("subject") or "")
        action = str(params.get("action") or "")
        resource = str(params.get("resource") or "")
        if not subject or not action or not resource:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "subject, action, resource required"))
            return
        perm = await _store().grant(subject, action, resource)
        await client.send_response(ok_response(frame.id, perm.model_dump(mode="json")))

    async def handle_revoke(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        subject = str(params.get("subject") or "")
        action = str(params.get("action") or "")
        resource = str(params.get("resource") or "")
        if not subject or not action or not resource:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "subject, action, resource required"))
            return
        await _store().revoke(subject, action, resource)
        await client.send_response(ok_response(frame.id, {"revoked": True}))

    return {
        "config.permissions.list":   handle_list,
        "config.permissions.grant":  handle_grant,
        "config.permissions.revoke": handle_revoke,
    }

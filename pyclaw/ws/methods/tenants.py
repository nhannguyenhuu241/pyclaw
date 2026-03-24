"""tenants.* WS RPC methods.

Mirrors Go's internal/gateway/methods/tenants.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_tenants_methods(pool):
    from pyclaw.store.pg.tenants import PGTenantStore
    from pyclaw.store.models import TenantData

    def _store():
        return PGTenantStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        tenants = await _store().list()
        await client.send_response(ok_response(frame.id, {
            "tenants": [t.model_dump(mode="json") for t in tenants],
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or params.get("slug") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id or slug required"))
            return
        store = _store()
        tenant = None
        try:
            tenant_id = uuid.UUID(id_str)
            tenant = await store.get(tenant_id)
        except ValueError:
            tenant = await store.get_by_slug(id_str)
        if not tenant:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "tenant not found"))
            return
        await client.send_response(ok_response(frame.id, tenant.model_dump(mode="json")))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        name = str(params.get("name") or "")
        slug = str(params.get("slug") or "")
        if not name or not slug:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name and slug required"))
            return
        tenant = TenantData(name=name, slug=slug, settings=params.get("settings"))
        created = await _store().create(tenant)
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
            tenant_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k != "id"}
        await _store().update(tenant_id, updates)
        await client.send_response(ok_response(frame.id, {"updated": True}))

    # ── User membership ───────────────────────────────────────────────────────

    async def handle_users_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("tenantId") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "tenantId required"))
            return
        try:
            tenant_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid tenantId"))
            return
        users = await _store().list_users(tenant_id)
        await client.send_response(ok_response(frame.id, {
            "users": [u.model_dump(mode="json") for u in users],
        }))

    async def handle_users_add(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        tenant_id_str = str(params.get("tenantId") or "")
        user_id = str(params.get("userId") or "")
        role = str(params.get("role") or "viewer")
        if not tenant_id_str or not user_id:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "tenantId and userId required"))
            return
        try:
            tenant_id = uuid.UUID(tenant_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid tenantId"))
            return
        await _store().add_user(tenant_id, user_id, role)
        await client.send_response(ok_response(frame.id, {"added": True}))

    async def handle_users_remove(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        tenant_id_str = str(params.get("tenantId") or "")
        user_id = str(params.get("userId") or "")
        if not tenant_id_str or not user_id:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "tenantId and userId required"))
            return
        try:
            tenant_id = uuid.UUID(tenant_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid tenantId"))
            return
        await _store().remove_user(tenant_id, user_id)
        await client.send_response(ok_response(frame.id, {"removed": True}))

    return {
        "tenants.list":         handle_list,
        "tenants.get":          handle_get,
        "tenants.create":       handle_create,
        "tenants.update":       handle_update,
        "tenants.users.list":   handle_users_list,
        "tenants.users.add":    handle_users_add,
        "tenants.users.remove": handle_users_remove,
    }

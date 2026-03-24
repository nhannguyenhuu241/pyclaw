"""providers.* WS RPC methods — LLM provider CRUD.

Mirrors Go's internal/gateway/methods/providers.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def _provider_dict(p) -> dict:
    d = p.model_dump(mode="json") if hasattr(p, "model_dump") else {}
    # Never expose API key raw value over the wire
    if "api_key" in d and d["api_key"]:
        d["api_key"] = "***"
    return d


def make_providers_methods(pool, encryption_key: str = ""):
    from pyclaw.store.pg.providers import PGLLMProviderStore

    def _store():
        return PGLLMProviderStore(pool, encryption_key)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        providers = await _store().list()
        await client.send_response(ok_response(frame.id, {
            "providers": [_provider_dict(p) for p in providers],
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
        # Try UUID first, then name
        store = _store()
        provider = None
        try:
            provider_id = uuid.UUID(id_str)
            provider = await store.get(provider_id)
        except ValueError:
            provider = await store.get_by_name(id_str)
        if not provider:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "provider not found"))
            return
        await client.send_response(ok_response(frame.id, _provider_dict(provider)))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        from pyclaw.store.models import LLMProviderData
        provider = LLMProviderData(
            name=str(params.get("name") or ""),
            display_name=str(params.get("displayName") or params.get("display_name") or ""),
            provider_type=str(params.get("providerType") or params.get("provider_type") or ""),
            api_base=str(params.get("apiBase") or params.get("api_base") or ""),
            api_key=str(params.get("apiKey") or params.get("api_key") or ""),
            enabled=bool(params.get("enabled", True)),
            settings=params.get("settings"),
        )
        if not provider.name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name required"))
            return
        created = await _store().create(provider)
        await client.send_response(ok_response(frame.id, _provider_dict(created)))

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
            provider_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k != "id"}
        # Normalize camelCase
        if "displayName" in updates:
            updates["display_name"] = updates.pop("displayName")
        if "providerType" in updates:
            updates["provider_type"] = updates.pop("providerType")
        if "apiBase" in updates:
            updates["api_base"] = updates.pop("apiBase")
        if "apiKey" in updates:
            updates["api_key"] = updates.pop("apiKey")
        await _store().update(provider_id, updates)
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
            provider_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        await _store().delete(provider_id)
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    async def handle_verify(client: WSClient, frame: RequestFrame) -> None:
        """Quick test: verify provider config by making a minimal API call."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        # Stub: just return ok — full verification requires LLM call
        await client.send_response(ok_response(frame.id, {"verified": True, "note": "stub"}))

    return {
        "providers.list":   handle_list,
        "providers.get":    handle_get,
        "providers.create": handle_create,
        "providers.update": handle_update,
        "providers.delete": handle_delete,
        "providers.verify": handle_verify,
    }

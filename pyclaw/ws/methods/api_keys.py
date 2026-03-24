"""api_keys.* WS RPC methods.

Mirrors Go's internal/gateway/methods/api_keys.go.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_api_keys_methods(pool):
    from pyclaw.store.pg.api_keys import PGAPIKeyStore
    from pyclaw.store.models import APIKeyData

    def _store():
        return PGAPIKeyStore(pool)

    def _key_dict(k, raw_key: str = "") -> dict:
        d = k.model_dump(mode="json") if hasattr(k, "model_dump") else {}
        if raw_key:
            d["key"] = raw_key  # only returned on create
        del d["key_hash"]  # never expose hash
        return d

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        keys = await _store().list(owner_id=client.user_id)
        await client.send_response(ok_response(frame.id, {
            "keys": [_key_dict(k) for k in keys],
        }))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        name = str(params.get("name") or "")
        if not name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name required"))
            return

        # Generate a new API key
        raw_key = "gck_" + secrets.token_urlsafe(32)
        prefix = raw_key[:12]
        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        scopes = list(params.get("scopes") or [])

        key_data = APIKeyData(
            name=name,
            prefix=prefix,
            key_hash=key_hash,
            scopes=scopes,
            owner_id=client.user_id,
            created_by=client.user_id,
        )
        created = await _store().create(key_data)
        result = _key_dict(created, raw_key=raw_key)
        await client.send_response(ok_response(frame.id, result))

    async def handle_revoke(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        id_str = str(params.get("id") or "") if isinstance(params, dict) else ""
        if not id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            key_id = uuid.UUID(id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        revoked = await _store().revoke(key_id)
        if not revoked:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "api key not found"))
            return
        await client.send_response(ok_response(frame.id, {"revoked": True}))

    return {
        "api_keys.list":   handle_list,
        "api_keys.create": handle_create,
        "api_keys.revoke": handle_revoke,
    }

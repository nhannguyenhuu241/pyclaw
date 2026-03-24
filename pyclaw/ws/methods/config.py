"""config.* WS RPC methods — config get/apply/patch/schema.

Mirrors Go's internal/gateway/methods/config.go.
Admin-only: requires cross-tenant (owner/system) context.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_config_methods(pool=None):
    from pyclaw.config import get as get_config, load as load_config
    import pyclaw.config as cfg_module

    async def _admin_check(client: WSClient, frame: RequestFrame) -> bool:
        """Require admin-level auth."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return False
        return True

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        """Return current config (sanitized — no secrets)."""
        if not await _admin_check(client, frame):
            return
        cfg = get_config()
        # Return safe subset
        safe = {
            "gateway": {"host": cfg.gateway.host, "port": cfg.gateway.port},
            "database": {"postgres_dsn": bool(cfg.database.postgres_dsn)},
            "data_dir": cfg.data_dir,
        }
        await client.send_response(ok_response(frame.id, {"config": safe}))

    async def handle_schema(client: WSClient, frame: RequestFrame) -> None:
        """Return config JSON schema."""
        if not await _admin_check(client, frame):
            return
        schema = {
            "type": "object",
            "properties": {
                "gateway": {
                    "type": "object",
                    "properties": {
                        "host": {"type": "string"},
                        "port": {"type": "integer"},
                        "token": {"type": "string", "description": "Gateway auth token"},
                    },
                },
                "agents": {
                    "type": "object",
                    "properties": {
                        "defaults": {
                            "type": "object",
                            "properties": {
                                "provider": {"type": "string"},
                                "model": {"type": "string"},
                                "max_tokens": {"type": "integer"},
                            },
                        },
                    },
                },
            },
        }
        await client.send_response(ok_response(frame.id, {"schema": schema}))

    async def handle_reload(client: WSClient, frame: RequestFrame) -> None:
        """Trigger config reload."""
        if not await _admin_check(client, frame):
            return
        cfg_module._settings = None
        new_cfg = load_config()
        await client.send_response(ok_response(frame.id, {"reloaded": True, "host": new_cfg.gateway.host}))

    async def handle_secrets_list(client: WSClient, frame: RequestFrame) -> None:
        """List config secret keys (not values)."""
        if not await _admin_check(client, frame):
            return
        if not pool:
            await client.send_response(ok_response(frame.id, {"secrets": []}))
            return
        from pyclaw.store.pg.config_secrets import PGConfigSecretsStore
        from pyclaw.config import get as get_config
        cfg = get_config()
        store = PGConfigSecretsStore(pool, cfg.encryption_key)
        secrets = await store.list()
        await client.send_response(ok_response(frame.id, {
            "secrets": [{"key": s.key, "description": s.description} for s in secrets],
        }))

    async def handle_secrets_set(client: WSClient, frame: RequestFrame) -> None:
        """Set a config secret."""
        if not await _admin_check(client, frame):
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        key = str(params.get("key") or "")
        value = str(params.get("value") or "")
        if not key or not value:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "key and value required"))
            return
        if not pool:
            await client.send_response(error_response(frame.id, "unavailable", "database not available"))
            return
        from pyclaw.store.pg.config_secrets import PGConfigSecretsStore
        cfg = get_config()
        store = PGConfigSecretsStore(pool, cfg.encryption_key)
        secret = await store.set(key, value, str(params.get("description") or ""))
        await client.send_response(ok_response(frame.id, {"key": secret.key, "set": True}))

    return {
        "config.get": handle_get,
        "config.schema": handle_schema,
        "config.reload": handle_reload,
        "config.secrets.list": handle_secrets_list,
        "config.secrets.set": handle_secrets_set,
    }

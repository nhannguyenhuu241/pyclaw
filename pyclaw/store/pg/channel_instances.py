"""PostgreSQL ChannelInstanceStore — CRUD + encrypted credentials.

Mirrors Go's internal/store/pg/channel_instances.go.
Table: channel_instances
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.crypto import decrypt, encrypt, is_encrypted
from pyclaw.logging_config import get_logger
from pyclaw.store.models import ChannelInstanceData

logger = get_logger("pyclaw.store.pg.channel_instances")

_SELECT = """
    id, name, display_name, channel_type, agent_id,
    credentials, config, enabled, created_by, created_at, updated_at, tenant_id
"""


def _decrypt_creds(raw: Optional[bytes], enc_key: str, name: str) -> Optional[dict]:
    if not raw:
        return None
    text = raw.decode() if isinstance(raw, (bytes, bytearray)) else raw
    if enc_key and text and is_encrypted(text):
        try:
            text = decrypt(text, enc_key)
        except Exception as exc:
            logger.warning("channel_instance.decrypt_failed", name=name, error=str(exc))
    try:
        return json.loads(text)
    except Exception:
        return None


def _row_to_instance(row: asyncpg.Record, enc_key: str = "") -> ChannelInstanceData:
    creds = _decrypt_creds(row["credentials"], enc_key, row["name"] or "")
    config = row["config"]
    if isinstance(config, (bytes, bytearray)):
        try:
            config = json.loads(config)
        except Exception:
            config = None
    elif isinstance(config, str):
        try:
            config = json.loads(config)
        except Exception:
            config = None
    return ChannelInstanceData(
        id=row["id"],
        name=row["name"] or "",
        display_name=row["display_name"] or "",
        channel_type=row["channel_type"] or "",
        agent_id=row["agent_id"],
        credentials=creds,
        config=config,
        enabled=bool(row["enabled"]),
        created_by=row["created_by"] or "",
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGChannelInstanceStore:
    def __init__(self, pool: asyncpg.Pool, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    def _encrypt_creds(self, creds: Optional[dict]) -> Optional[bytes]:
        if not creds:
            return None
        raw = json.dumps(creds).encode()
        if self._enc_key:
            encrypted = encrypt(raw.decode(), self._enc_key)
            return encrypted.encode()
        return raw

    async def create(self, inst: ChannelInstanceData) -> None:
        if not inst.id:
            inst.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        creds_bytes = self._encrypt_creds(inst.credentials)
        config_json = json.dumps(inst.config) if inst.config else "{}"
        await self._pool.execute(
            f"""
            INSERT INTO channel_instances
                (id, name, display_name, channel_type, agent_id,
                 credentials, config, enabled, created_by, created_at, updated_at, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9,$10,$11,$12)
            """,
            inst.id, inst.name, inst.display_name or None, inst.channel_type,
            inst.agent_id, creds_bytes, config_json,
            inst.enabled, inst.created_by, now, now, inst.tenant_id,
        )

    async def get(self, inst_id: UUID) -> Optional[ChannelInstanceData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM channel_instances WHERE id = $1", inst_id,
        )
        return _row_to_instance(row, self._enc_key) if row else None

    async def get_by_name(self, name: str) -> Optional[ChannelInstanceData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM channel_instances WHERE name = $1", name,
        )
        return _row_to_instance(row, self._enc_key) if row else None

    async def list_enabled(self) -> list[ChannelInstanceData]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM channel_instances WHERE enabled = true ORDER BY name",
        )
        return [_row_to_instance(r, self._enc_key) for r in rows]

    async def list_all(self) -> list[ChannelInstanceData]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM channel_instances ORDER BY name",
        )
        return [_row_to_instance(r, self._enc_key) for r in rows]

    async def update(self, inst_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "credentials" in updates:
            creds = updates["credentials"]
            if isinstance(creds, dict):
                # Merge with existing credentials
                existing = await self._pool.fetchval(
                    "SELECT credentials FROM channel_instances WHERE id = $1", inst_id,
                )
                existing_dict = _decrypt_creds(existing, self._enc_key, str(inst_id)) or {}
                existing_dict.update(creds)
                updates["credentials"] = self._encrypt_creds(existing_dict)
        if "config" in updates and isinstance(updates["config"], dict):
            updates["config"] = json.dumps(updates["config"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("channel_instances", "id", updates)
        values.append(inst_id)
        await self._pool.execute(sql, *values)

    async def delete(self, inst_id: UUID) -> None:
        await self._pool.execute(
            "DELETE FROM channel_instances WHERE id = $1", inst_id,
        )

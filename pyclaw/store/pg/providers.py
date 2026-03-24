"""PostgreSQL LLMProviderStore — CRUD + encrypted API keys.

Mirrors Go's internal/store/pg/providers.go.
Table: llm_providers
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
from pyclaw.store.models import LLMProviderData

logger = get_logger("pyclaw.store.pg.providers")

_SELECT = """
    id, name, display_name, provider_type, api_base, api_key,
    enabled, settings, created_at, updated_at, tenant_id
"""


def _row_to_provider(row: asyncpg.Record, enc_key: str = "") -> LLMProviderData:
    raw_key = row["api_key"] or ""
    if enc_key and raw_key and is_encrypted(raw_key):
        try:
            raw_key = decrypt(raw_key, enc_key)
        except Exception as exc:
            logger.warning("provider.decrypt_failed", name=row["name"], error=str(exc))

    settings = row["settings"]
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except Exception:
            settings = {}

    return LLMProviderData(
        id=row["id"],
        name=row["name"] or "",
        display_name=row["display_name"] or "",
        provider_type=row["provider_type"] or "",
        api_base=row["api_base"] or "",
        api_key=raw_key,
        enabled=bool(row["enabled"]),
        settings=settings,
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGLLMProviderStore:
    def __init__(self, pool: asyncpg.Pool, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    def _encrypt(self, api_key: str) -> str:
        if not api_key or not self._enc_key:
            return api_key
        if is_encrypted(api_key):
            return api_key
        return encrypt(api_key, self._enc_key)

    async def create(self, p: LLMProviderData) -> LLMProviderData:
        if not p.id:
            p.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        settings_json = json.dumps(p.settings or {})
        await self._pool.execute(
            f"""
            INSERT INTO llm_providers
                (id, name, display_name, provider_type, api_base, api_key,
                 enabled, settings, created_at, updated_at, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10,$11)
            """,
            p.id, p.name, p.display_name, p.provider_type, p.api_base or "",
            self._encrypt(p.api_key), p.enabled, settings_json,
            now, now, p.tenant_id,
        )
        p.created_at = now
        p.updated_at = now
        return p

    async def get(self, provider_id: UUID) -> Optional[LLMProviderData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM llm_providers WHERE id = $1", provider_id,
        )
        return _row_to_provider(row, self._enc_key) if row else None

    async def get_by_name(self, name: str) -> Optional[LLMProviderData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM llm_providers WHERE name = $1", name,
        )
        return _row_to_provider(row, self._enc_key) if row else None

    async def list(self) -> list[LLMProviderData]:
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM llm_providers ORDER BY name",
        )
        return [_row_to_provider(r, self._enc_key) for r in rows]

    async def update(self, provider_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "api_key" in updates and updates["api_key"]:
            updates["api_key"] = self._encrypt(updates["api_key"])
        if "settings" in updates and isinstance(updates["settings"], dict):
            updates["settings"] = json.dumps(updates["settings"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("llm_providers", "id", updates)
        values.append(provider_id)
        await self._pool.execute(sql, *values)

    async def delete(self, provider_id: UUID) -> None:
        await self._pool.execute(
            "DELETE FROM llm_providers WHERE id = $1", provider_id,
        )

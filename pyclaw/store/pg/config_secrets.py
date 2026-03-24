"""PostgreSQL ConfigSecretsStore — encrypted config secret CRUD.

Mirrors Go's internal/store/pg/config_secrets.go.
Table: config_secrets
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.crypto import decrypt, encrypt, is_encrypted
from pyclaw.store.models import ConfigSecretData


def _row_to_secret(row: asyncpg.Record, enc_key: str = "") -> ConfigSecretData:
    value = row["value"] or ""
    if enc_key and is_encrypted(value):
        try:
            value = decrypt(value, enc_key)
        except Exception:
            pass
    return ConfigSecretData(
        id=row["id"],
        key=row["key"] or "",
        value=value,
        description=row["description"] or "",
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGConfigSecretsStore:
    def __init__(self, pool: asyncpg.Pool, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    def _encrypt(self, value: str) -> str:
        if not value or not self._enc_key:
            return value
        return encrypt(value, self._enc_key)

    async def set(
        self,
        key: str,
        value: str,
        description: str = "",
        tenant_id: Optional[UUID] = None,
    ) -> ConfigSecretData:
        now = datetime.now(timezone.utc)
        secret_id = uuid.uuid4()
        encrypted = self._encrypt(value)
        row = await self._pool.fetchrow(
            """
            INSERT INTO config_secrets (id, key, value, description, tenant_id, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7)
            ON CONFLICT (key, COALESCE(tenant_id, '00000000-0000-0000-0000-000000000000'))
            DO UPDATE SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = EXCLUDED.updated_at
            RETURNING id, key, value, description, tenant_id, created_at, updated_at
            """,
            secret_id, key, encrypted, description or "", tenant_id, now, now,
        )
        return _row_to_secret(row, self._enc_key)

    async def get(self, key: str, tenant_id: Optional[UUID] = None) -> Optional[ConfigSecretData]:
        if tenant_id:
            row = await self._pool.fetchrow(
                "SELECT id, key, value, description, tenant_id, created_at, updated_at FROM config_secrets WHERE key = $1 AND tenant_id = $2",
                key, tenant_id,
            )
        else:
            row = await self._pool.fetchrow(
                "SELECT id, key, value, description, tenant_id, created_at, updated_at FROM config_secrets WHERE key = $1",
                key,
            )
        return _row_to_secret(row, self._enc_key) if row else None

    async def list(self, tenant_id: Optional[UUID] = None) -> list[ConfigSecretData]:
        if tenant_id:
            rows = await self._pool.fetch(
                "SELECT id, key, value, description, tenant_id, created_at, updated_at FROM config_secrets WHERE tenant_id = $1 ORDER BY key",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                "SELECT id, key, value, description, tenant_id, created_at, updated_at FROM config_secrets ORDER BY key",
            )
        return [_row_to_secret(r, self._enc_key) for r in rows]

    async def delete(self, key: str, tenant_id: Optional[UUID] = None) -> bool:
        if tenant_id:
            result = await self._pool.execute(
                "DELETE FROM config_secrets WHERE key = $1 AND tenant_id = $2", key, tenant_id,
            )
        else:
            result = await self._pool.execute(
                "DELETE FROM config_secrets WHERE key = $1", key,
            )
        return result == "DELETE 1"

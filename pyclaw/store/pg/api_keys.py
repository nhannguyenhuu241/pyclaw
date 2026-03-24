"""PostgreSQL APIKeyStore — full CRUD.

Mirrors Go's internal/store/pg/api_keys.go.
Table: api_keys
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import APIKeyData

_SELECT = """
    id, name, prefix, key_hash, scopes, owner_id,
    expires_at, last_used_at, revoked, created_by, created_at, updated_at
"""


def _row_to_api_key(row: asyncpg.Record) -> APIKeyData:
    scopes = row["scopes"]
    if isinstance(scopes, str):
        try:
            scopes = json.loads(scopes)
        except Exception:
            scopes = []
    return APIKeyData(
        id=row["id"],
        name=row["name"] or "",
        prefix=row["prefix"] or "",
        key_hash=row["key_hash"] or "",
        scopes=list(scopes) if scopes else [],
        owner_id=row["owner_id"],
        expires_at=row["expires_at"],
        last_used_at=row["last_used_at"],
        revoked=bool(row["revoked"]),
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGAPIKeyStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get_by_hash(self, key_hash: str) -> Optional[APIKeyData]:
        row = await self._pool.fetchrow(
            f"""SELECT {_SELECT} FROM api_keys
                WHERE key_hash = $1 AND NOT revoked
                  AND (expires_at IS NULL OR expires_at > now())""",
            key_hash,
        )
        return _row_to_api_key(row) if row else None

    async def update_last_used(self, key_id: UUID) -> None:
        await self._pool.execute(
            "UPDATE api_keys SET last_used_at = now() WHERE id = $1", key_id,
        )

    async def list(
        self,
        owner_id: str = "",
        tenant_id: Optional[UUID] = None,
        include_revoked: bool = False,
    ) -> list[APIKeyData]:
        conditions: list[str] = []
        args: list = []
        idx = 1
        if owner_id:
            conditions.append(f"owner_id = ${idx}")
            args.append(owner_id)
            idx += 1
        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if not include_revoked:
            conditions.append("NOT revoked")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM api_keys {where} ORDER BY created_at DESC",
            *args,
        )
        return [_row_to_api_key(r) for r in rows]

    async def create(self, key: APIKeyData) -> APIKeyData:
        if not key.id:
            key.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        scopes_json = json.dumps(key.scopes or [])
        await self._pool.execute(
            """
            INSERT INTO api_keys
                (id, name, prefix, key_hash, scopes, owner_id, expires_at,
                 revoked, created_by, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5::jsonb,$6,$7,$8,$9,$10,$11)
            """,
            key.id, key.name, key.prefix, key.key_hash, scopes_json,
            key.owner_id, key.expires_at, False,
            key.created_by, now, now,
        )
        key.created_at = now
        key.updated_at = now
        return key

    async def revoke(self, key_id: UUID) -> bool:
        result = await self._pool.execute(
            "UPDATE api_keys SET revoked = true, updated_at = now() WHERE id = $1",
            key_id,
        )
        return result == "UPDATE 1"

    async def get(self, key_id: UUID) -> Optional[APIKeyData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM api_keys WHERE id = $1", key_id,
        )
        return _row_to_api_key(row) if row else None

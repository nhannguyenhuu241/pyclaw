"""PostgreSQL TenantConfigStore — per-tenant tool/skill config overrides.

Mirrors Go's internal/store/pg/tenant_configs.go.
Table: tenant_configs
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import TenantConfigData


def _row_to_config(row: asyncpg.Record) -> TenantConfigData:
    value = row["config_value"]
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except Exception:
            pass
    return TenantConfigData(
        id=row["id"],
        tenant_id=row["tenant_id"],
        config_key=row["config_key"] or "",
        config_value=value,
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


class PGTenantConfigStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get(self, tenant_id: UUID, key: str) -> Optional[Any]:
        row = await self._pool.fetchrow(
            "SELECT config_value FROM tenant_configs WHERE tenant_id = $1 AND config_key = $2",
            tenant_id, key,
        )
        if not row:
            return None
        value = row["config_value"]
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return value
        return value

    async def set(self, tenant_id: UUID, key: str, value: Any) -> None:
        now = datetime.now(timezone.utc)
        value_json = json.dumps(value) if not isinstance(value, str) else value
        await self._pool.execute(
            """
            INSERT INTO tenant_configs (id, tenant_id, config_key, config_value, created_at, updated_at)
            VALUES ($1,$2,$3,$4::jsonb,$5,$6)
            ON CONFLICT (tenant_id, config_key)
            DO UPDATE SET config_value = EXCLUDED.config_value, updated_at = EXCLUDED.updated_at
            """,
            uuid.uuid4(), tenant_id, key, value_json, now, now,
        )

    async def list(self, tenant_id: UUID) -> list[TenantConfigData]:
        rows = await self._pool.fetch(
            """SELECT id, tenant_id, config_key, config_value, created_at, updated_at
               FROM tenant_configs WHERE tenant_id = $1 ORDER BY config_key""",
            tenant_id,
        )
        return [_row_to_config(r) for r in rows]

    async def delete(self, tenant_id: UUID, key: str) -> None:
        await self._pool.execute(
            "DELETE FROM tenant_configs WHERE tenant_id = $1 AND config_key = $2",
            tenant_id, key,
        )

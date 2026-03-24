"""PostgreSQL BuiltinToolStore — tool metadata + tenant overrides.

Mirrors Go's internal/store/pg/builtin_tools.go.
Table: builtin_tools (or agent_tool_configs)
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import BuiltinToolData


def _row_to_tool(row: asyncpg.Record) -> BuiltinToolData:
    config = row.get("config")
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except Exception:
            config = None
    return BuiltinToolData(
        id=row["id"],
        tool_name=row["tool_name"] or "",
        display_name=row.get("display_name") or "",
        description=row.get("description") or "",
        enabled=bool(row.get("enabled", True)),
        config=config,
        tenant_id=row.get("tenant_id"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


class PGBuiltinToolStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list(self, tenant_id: Optional[UUID] = None) -> list[BuiltinToolData]:
        if tenant_id:
            rows = await self._pool.fetch(
                """SELECT id, tool_name, display_name, description, enabled, config, tenant_id, created_at, updated_at
                   FROM builtin_tool_configs WHERE tenant_id = $1 ORDER BY tool_name""",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                "SELECT id, tool_name, display_name, description, enabled, config, tenant_id, created_at, updated_at FROM builtin_tool_configs ORDER BY tool_name",
            )
        return [_row_to_tool(r) for r in rows]

    async def get(self, tool_name: str, tenant_id: Optional[UUID] = None) -> Optional[BuiltinToolData]:
        if tenant_id:
            row = await self._pool.fetchrow(
                """SELECT id, tool_name, display_name, description, enabled, config, tenant_id, created_at, updated_at
                   FROM builtin_tool_configs WHERE tool_name = $1 AND tenant_id = $2""",
                tool_name, tenant_id,
            )
        else:
            row = await self._pool.fetchrow(
                "SELECT id, tool_name, display_name, description, enabled, config, tenant_id, created_at, updated_at FROM builtin_tool_configs WHERE tool_name = $1",
                tool_name,
            )
        return _row_to_tool(row) if row else None

    async def upsert(self, tool: BuiltinToolData) -> None:
        if not tool.id:
            tool.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        config_json = json.dumps(tool.config or {})
        await self._pool.execute(
            """
            INSERT INTO builtin_tool_configs
                (id, tool_name, display_name, description, enabled, config, tenant_id, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9)
            ON CONFLICT (tool_name, COALESCE(tenant_id,'00000000-0000-0000-0000-000000000000'))
            DO UPDATE SET
                enabled = EXCLUDED.enabled, config = EXCLUDED.config,
                display_name = EXCLUDED.display_name, description = EXCLUDED.description,
                updated_at = EXCLUDED.updated_at
            """,
            tool.id, tool.tool_name, tool.display_name or "", tool.description or "",
            tool.enabled, config_json, tool.tenant_id, now, now,
        )

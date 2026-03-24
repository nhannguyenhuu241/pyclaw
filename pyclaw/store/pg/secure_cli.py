"""PostgreSQL SecureCLIStore — CLI credential state.

Mirrors Go's internal/store/pg/secure_cli.go.
Table: secure_cli_state
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import SecureCLIData


def _row_to_cli(row: asyncpg.Record) -> SecureCLIData:
    meta = row.get("metadata")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return SecureCLIData(
        id=row["id"],
        agent_id=row["agent_id"],
        state=row["state"] or "",
        metadata=meta,
        tenant_id=row.get("tenant_id"),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )


class PGSecureCLIStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get(self, agent_id: UUID) -> Optional[SecureCLIData]:
        row = await self._pool.fetchrow(
            "SELECT id, agent_id, state, metadata, tenant_id, created_at, updated_at FROM secure_cli_state WHERE agent_id = $1",
            agent_id,
        )
        return _row_to_cli(row) if row else None

    async def upsert(self, data: SecureCLIData) -> SecureCLIData:
        if not data.id:
            data.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        meta_json = json.dumps(data.metadata or {})
        row = await self._pool.fetchrow(
            """
            INSERT INTO secure_cli_state (id, agent_id, state, metadata, tenant_id, created_at, updated_at)
            VALUES ($1,$2,$3,$4::jsonb,$5,$6,$7)
            ON CONFLICT (agent_id) DO UPDATE SET
                state = EXCLUDED.state, metadata = EXCLUDED.metadata, updated_at = EXCLUDED.updated_at
            RETURNING id, agent_id, state, metadata, tenant_id, created_at, updated_at
            """,
            data.id, data.agent_id, data.state, meta_json,
            data.tenant_id, now, now,
        )
        return _row_to_cli(row)

    async def delete(self, agent_id: UUID) -> None:
        await self._pool.execute(
            "DELETE FROM secure_cli_state WHERE agent_id = $1", agent_id,
        )

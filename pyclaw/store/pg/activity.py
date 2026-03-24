"""PostgreSQL ActivityStore — audit/activity log.

Mirrors Go's internal/store/pg/activity_store.go.
Table: activity_logs
"""
from __future__ import annotations

import json
import uuid
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import ActivityLogData


def _row_to_activity(row: asyncpg.Record) -> ActivityLogData:
    details = row["details"]
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except Exception:
            details = None
    return ActivityLogData(
        id=row["id"],
        actor_type=row["actor_type"] or "",
        actor_id=row["actor_id"] or "",
        action=row["action"] or "",
        entity_type=row["entity_type"] or "",
        entity_id=row["entity_id"] or "",
        details=details,
        ip_address=row["ip_address"] or "",
        created_at=row["created_at"],
    )


class PGActivityStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def log(
        self,
        actor_type: str,
        actor_id: str,
        action: str,
        entity_type: str = "",
        entity_id: str = "",
        details: Optional[dict] = None,
        ip_address: str = "",
        tenant_id: Optional[UUID] = None,
    ) -> None:
        details_json = json.dumps(details or {})
        await self._pool.execute(
            """
            INSERT INTO activity_logs
                (actor_type, actor_id, action, entity_type, entity_id,
                 details, ip_address, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8)
            """,
            actor_type, actor_id, action, entity_type or "", entity_id or "",
            details_json, ip_address or "", tenant_id,
        )

    async def list(
        self,
        actor_type: str = "",
        actor_id: str = "",
        action: str = "",
        entity_type: str = "",
        entity_id: str = "",
        tenant_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ActivityLogData]:
        conditions = []
        args: list = []
        idx = 1

        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if actor_type:
            conditions.append(f"actor_type = ${idx}")
            args.append(actor_type)
            idx += 1
        if actor_id:
            conditions.append(f"actor_id = ${idx}")
            args.append(actor_id)
            idx += 1
        if action:
            conditions.append(f"action = ${idx}")
            args.append(action)
            idx += 1
        if entity_type:
            conditions.append(f"entity_type = ${idx}")
            args.append(entity_type)
            idx += 1
        if entity_id:
            conditions.append(f"entity_id = ${idx}")
            args.append(entity_id)
            idx += 1

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        args.extend([limit, offset])
        rows = await self._pool.fetch(
            f"""SELECT id, actor_type, actor_id, action,
                       COALESCE(entity_type,'') AS entity_type,
                       COALESCE(entity_id,'') AS entity_id,
                       COALESCE(details,'null'::jsonb) AS details,
                       COALESCE(ip_address,'') AS ip_address,
                       created_at
                FROM activity_logs {where}
                ORDER BY created_at DESC
                LIMIT ${idx} OFFSET ${idx+1}""",
            *args,
        )
        return [_row_to_activity(r) for r in rows]

"""PostgreSQL ConfigPermissionStore — config access permission matrix.

Mirrors Go's internal/store/pg/config_permissions.go.
Table: config_permissions
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import ConfigPermissionData


def _row_to_perm(row: asyncpg.Record) -> ConfigPermissionData:
    return ConfigPermissionData(
        id=row["id"],
        subject=row["subject"] or "",
        action=row["action"] or "",
        resource=row["resource"] or "",
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
    )


class PGConfigPermissionStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def grant(
        self,
        subject: str,
        action: str,
        resource: str,
        tenant_id: Optional[UUID] = None,
    ) -> ConfigPermissionData:
        now = datetime.now(timezone.utc)
        perm_id = uuid.uuid4()
        row = await self._pool.fetchrow(
            """
            INSERT INTO config_permissions (id, subject, action, resource, tenant_id, created_at)
            VALUES ($1,$2,$3,$4,$5,$6)
            ON CONFLICT (subject, action, resource, COALESCE(tenant_id,'00000000-0000-0000-0000-000000000000'))
            DO UPDATE SET created_at = config_permissions.created_at
            RETURNING id, subject, action, resource, tenant_id, created_at
            """,
            perm_id, subject, action, resource, tenant_id, now,
        )
        return _row_to_perm(row)

    async def revoke(
        self,
        subject: str,
        action: str,
        resource: str,
        tenant_id: Optional[UUID] = None,
    ) -> None:
        if tenant_id:
            await self._pool.execute(
                "DELETE FROM config_permissions WHERE subject=$1 AND action=$2 AND resource=$3 AND tenant_id=$4",
                subject, action, resource, tenant_id,
            )
        else:
            await self._pool.execute(
                "DELETE FROM config_permissions WHERE subject=$1 AND action=$2 AND resource=$3",
                subject, action, resource,
            )

    async def list(
        self, subject: str = "", tenant_id: Optional[UUID] = None,
    ) -> list[ConfigPermissionData]:
        conditions = []
        args: list = []
        idx = 1
        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if subject:
            conditions.append(f"subject = ${idx}")
            args.append(subject)
            idx += 1
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = await self._pool.fetch(
            f"SELECT id, subject, action, resource, tenant_id, created_at FROM config_permissions {where} ORDER BY subject, action",
            *args,
        )
        return [_row_to_perm(r) for r in rows]

    async def check(
        self,
        subject: str,
        action: str,
        resource: str,
        tenant_id: Optional[UUID] = None,
    ) -> bool:
        if tenant_id:
            count = await self._pool.fetchval(
                """SELECT COUNT(*) FROM config_permissions
                   WHERE subject=$1 AND action=$2 AND resource=$3 AND tenant_id=$4""",
                subject, action, resource, tenant_id,
            )
        else:
            count = await self._pool.fetchval(
                "SELECT COUNT(*) FROM config_permissions WHERE subject=$1 AND action=$2 AND resource=$3",
                subject, action, resource,
            )
        return (count or 0) > 0

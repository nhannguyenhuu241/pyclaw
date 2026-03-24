"""PostgreSQL TenantStore — tenant CRUD + user membership.

Mirrors Go's internal/store/pg/tenant_store.go.
Tables: tenants, tenant_users
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import TenantData, TenantUserData

_MASTER_TENANT_ID = UUID("00000000-0000-0000-0000-000000000001")


def _row_to_tenant(row: asyncpg.Record) -> TenantData:
    settings = row["settings"]
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except Exception:
            settings = {}
    return TenantData(
        id=row["id"],
        name=row["name"] or "",
        slug=row["slug"] or "",
        status=row["status"] or "active",
        settings=settings,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_user(row: asyncpg.Record) -> TenantUserData:
    meta = row["metadata"]
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return TenantUserData(
        id=row["id"],
        tenant_id=row["tenant_id"],
        user_id=row["user_id"] or "",
        display_name=row["display_name"],
        role=row["role"] or "viewer",
        metadata=meta,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGTenantStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ── Tenant CRUD ───────────────────────────────────────────────────────────

    async def create(self, tenant: TenantData) -> TenantData:
        if not tenant.id:
            tenant.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        settings_json = json.dumps(tenant.settings or {})
        await self._pool.execute(
            """
            INSERT INTO tenants (id, name, slug, status, settings, created_at, updated_at)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7)
            """,
            tenant.id, tenant.name, tenant.slug, tenant.status or "active",
            settings_json, now, now,
        )
        tenant.created_at = now
        tenant.updated_at = now
        return tenant

    async def get(self, tenant_id: UUID) -> Optional[TenantData]:
        row = await self._pool.fetchrow(
            """SELECT id, name, slug, status, settings, created_at, updated_at
               FROM tenants WHERE id = $1""",
            tenant_id,
        )
        return _row_to_tenant(row) if row else None

    async def get_by_slug(self, slug: str) -> Optional[TenantData]:
        row = await self._pool.fetchrow(
            """SELECT id, name, slug, status, settings, created_at, updated_at
               FROM tenants WHERE slug = $1""",
            slug,
        )
        return _row_to_tenant(row) if row else None

    async def list(self) -> list[TenantData]:
        rows = await self._pool.fetch(
            "SELECT id, name, slug, status, settings, created_at, updated_at FROM tenants ORDER BY created_at",
        )
        return [_row_to_tenant(r) for r in rows]

    async def update(self, tenant_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        if "settings" in updates and isinstance(updates["settings"], dict):
            updates["settings"] = json.dumps(updates["settings"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("tenants", "id", updates)
        values.append(tenant_id)
        await self._pool.execute(sql, *values)

    # ── Tenant-user membership ────────────────────────────────────────────────

    async def add_user(self, tenant_id: UUID, user_id: str, role: str) -> None:
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO tenant_users (id, tenant_id, user_id, role, created_at, updated_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (tenant_id, user_id)
            DO UPDATE SET role = EXCLUDED.role, updated_at = EXCLUDED.updated_at
            """,
            uuid.uuid4(), tenant_id, user_id, role, now, now,
        )

    async def remove_user(self, tenant_id: UUID, user_id: str) -> None:
        await self._pool.execute(
            "DELETE FROM tenant_users WHERE tenant_id = $1 AND user_id = $2",
            tenant_id, user_id,
        )

    async def get_user_role(self, tenant_id: UUID, user_id: str) -> str:
        val = await self._pool.fetchval(
            "SELECT role FROM tenant_users WHERE tenant_id = $1 AND user_id = $2",
            tenant_id, user_id,
        )
        return val or ""

    async def list_users(self, tenant_id: UUID) -> list[TenantUserData]:
        rows = await self._pool.fetch(
            """SELECT id, tenant_id, user_id, display_name, role, metadata, created_at, updated_at
               FROM tenant_users WHERE tenant_id = $1 ORDER BY created_at""",
            tenant_id,
        )
        return [_row_to_user(r) for r in rows]

    async def resolve_user_tenant(self, user_id: str) -> UUID:
        tid = await self._pool.fetchval(
            "SELECT tenant_id FROM tenant_users WHERE user_id = $1 ORDER BY created_at LIMIT 1",
            user_id,
        )
        return tid if tid else _MASTER_TENANT_ID

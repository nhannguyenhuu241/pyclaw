"""Skills CRUD mixin — mirrors Go internal/store/pg/skills_crud.go.

Provides create, update, delete, get_by_slug, list_skills_admin, toggle_skill.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.skills_crud")

_SELECT = """
    id, name, slug, description, owner_id, visibility, version, status,
    file_path, file_size, file_hash, tenant_id, enabled, created_at, updated_at
"""


def _row_to_dict(row: asyncpg.Record) -> dict:
    return dict(row)


class SkillCRUDMixin:
    """Mixin for skill CRUD operations.

    Requires self._pool: asyncpg.Pool.
    Table: skills — id, name, slug, description, owner_id, visibility, version,
                     status, file_path, file_size, file_hash, tenant_id, enabled,
                     created_at, updated_at
    """

    _pool: asyncpg.Pool

    async def create_skill(
        self,
        name: str,
        slug: str,
        description: Optional[str],
        owner_id: str,
        visibility: str,
        version: int,
        file_path: str,
        file_size: int,
        file_hash: Optional[str],
        tenant_id: UUID,
    ) -> UUID:
        """Insert a new skill row and return the generated UUID."""
        skill_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO skills
                (id, name, slug, description, owner_id, visibility, version, status,
                 file_path, file_size, file_hash, tenant_id, enabled, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,'active',$8,$9,$10,$11,true,$12,$13)
            """,
            skill_id, name, slug, description, owner_id, visibility, version,
            file_path, file_size, file_hash, tenant_id, now, now,
        )
        logger.info("skill_created", skill_id=str(skill_id), slug=slug, tenant=str(tenant_id))
        return skill_id

    async def update_skill(
        self,
        skill_id: UUID,
        tenant_id: UUID,
        updates: dict,
    ) -> None:
        """Partially update a skill. Only whitelisted string fields are updated."""
        from pyclaw.store.pg.helpers import build_update_query

        if not updates:
            return

        # build_update_query expects WHERE to be last value, col = "id"
        sql, values = build_update_query("skills", "id", updates)
        # Append tenant_id guard: we re-write the query to scope to tenant
        # build_update_query ends with "WHERE id = $N RETURNING *"
        # Add AND tenant_id = $N+1
        n = len(values) + 1  # next param index (id is already appended)
        sql = sql.replace("WHERE id = $", f"WHERE id = $") \
                 .replace("RETURNING *", f"AND tenant_id = ${n + 1} RETURNING *")
        values.append(skill_id)
        values.append(tenant_id)
        await self._pool.execute(sql, *values)

    async def delete_skill(self, skill_id: UUID, tenant_id: UUID) -> bool:
        """Soft-delete a skill (set status='deleted')."""
        result = await self._pool.execute(
            """UPDATE skills SET status = 'deleted', updated_at = NOW()
               WHERE id = $1 AND tenant_id = $2""",
            skill_id, tenant_id,
        )
        return result == "UPDATE 1"

    async def get_skill_by_slug(self, slug: str, tenant_id: UUID) -> Optional[dict]:
        """Fetch a single skill by slug within a tenant."""
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM skills WHERE slug = $1 AND tenant_id = $2 AND status != 'deleted'",
            slug, tenant_id,
        )
        return _row_to_dict(row) if row else None

    async def list_skills_admin(self, tenant_id: UUID, limit: int = 100) -> list[dict]:
        """List all non-deleted skills for a tenant (admin view)."""
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM skills WHERE tenant_id = $1 AND status != 'deleted' "
            f"ORDER BY name ASC LIMIT $2",
            tenant_id, limit,
        )
        return [_row_to_dict(r) for r in rows]

    async def toggle_skill(self, skill_id: UUID, tenant_id: UUID) -> bool:
        """Toggle enabled flag and return the new value."""
        row = await self._pool.fetchrow(
            """UPDATE skills SET enabled = NOT enabled, updated_at = NOW()
               WHERE id = $1 AND tenant_id = $2
               RETURNING enabled""",
            skill_id, tenant_id,
        )
        if row is None:
            return False
        return bool(row["enabled"])

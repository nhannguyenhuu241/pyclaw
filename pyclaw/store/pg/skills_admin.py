"""Skills administration operations — bulk ops and cleanup.

Mirrors Go internal/store/pg/skills_crud.go (admin portions).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.skills_admin")

_LIST_ALL = """
SELECT id, name, slug, description, owner_id, visibility, version, status,
       file_path, file_size, file_hash, tenant_id, enabled, created_at, updated_at
FROM skills
WHERE tenant_id = $1
{status_filter}
ORDER BY name ASC
"""

_GET_STATS = """
SELECT
    s.id,
    s.name,
    COUNT(ul.id) AS use_count,
    MAX(ul.created_at) AS last_used_at
FROM skills s
LEFT JOIN skill_usage_logs ul ON ul.skill_id = s.id
WHERE s.id = $1 AND s.tenant_id = $2
GROUP BY s.id, s.name
"""

_BULK_ENABLE = """
UPDATE skills
SET enabled = TRUE, updated_at = NOW()
WHERE id = ANY($1::uuid[]) AND tenant_id = $2
"""

_CLEANUP_DELETED = """
DELETE FROM skills
WHERE tenant_id = $1
  AND status = 'deleted'
  AND updated_at < $2
"""


class SkillsAdminMixin:
    """Mix into a PG store class that has self._pool (asyncpg.Pool).

    Provides admin-level skill management operations.
    """

    async def list_all_skills(
        self,
        tenant_id: UUID,
        include_disabled: bool = False,
    ) -> list[dict]:
        """Admin listing of all skills for a tenant.

        When include_disabled is False, only enabled=TRUE rows are returned.
        """
        status_filter = "" if include_disabled else "AND enabled = TRUE"
        sql = _LIST_ALL.format(status_filter=status_filter)
        rows = await self._pool.fetch(sql, tenant_id)
        return [dict(row) for row in rows]

    async def get_skill_stats(self, skill_id: UUID, tenant_id: UUID) -> dict:
        """Return usage statistics for a skill.

        Falls back to zero-counts when no usage logs table exists.
        """
        try:
            row = await self._pool.fetchrow(_GET_STATS, skill_id, tenant_id)
            if row is None:
                return {"id": str(skill_id), "use_count": 0, "last_used_at": None}
            return {
                "id": str(row["id"]),
                "name": row["name"],
                "use_count": int(row["use_count"] or 0),
                "last_used_at": row["last_used_at"],
            }
        except Exception as exc:
            logger.warning("skills_admin.get_stats_failed", skill_id=str(skill_id), error=str(exc))
            return {"id": str(skill_id), "use_count": 0, "last_used_at": None}

    async def bulk_enable(self, skill_ids: list[UUID], tenant_id: UUID) -> int:
        """Enable multiple skills in a single query. Returns count updated."""
        if not skill_ids:
            return 0
        status = await self._pool.execute(_BULK_ENABLE, skill_ids, tenant_id)
        # asyncpg returns "UPDATE N"
        parts = (status or "").split()
        return int(parts[-1]) if parts else 0

    async def cleanup_deleted(
        self,
        tenant_id: UUID,
        older_than_days: int = 30,
    ) -> int:
        """Hard-delete soft-deleted skills older than N days. Returns count removed."""
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=older_than_days)
        status = await self._pool.execute(_CLEANUP_DELETED, tenant_id, cutoff)
        parts = (status or "").split()
        removed = int(parts[-1]) if parts else 0
        logger.info(
            "skills_admin.cleanup_deleted",
            tenant_id=str(tenant_id),
            removed=removed,
            older_than_days=older_than_days,
        )
        return removed

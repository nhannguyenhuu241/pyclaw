"""Skills file content management.

Mirrors Go internal/store/pg/skills_content.go.
Mix into PGSkillStore for versioned content management.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.skills_content")


def _row_to_dict(row: Any) -> dict:
    return dict(row)


class SkillsContentMixin:
    """Methods to mix into PGSkillStore for skill content management.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def get_skill_content(self, skill_id: UUID, tenant_id: UUID) -> Optional[str]:
        """Read skill file content from disk (file_path stored in DB)."""
        row = await self._pool.fetchrow(
            "SELECT file_path FROM skills WHERE id = $1 AND tenant_id = $2 AND deleted_at IS NULL",
            skill_id,
            tenant_id,
        )
        if not row or not row["file_path"]:
            return None
        file_path = row["file_path"]
        try:
            return Path(file_path).read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("skill_content_read_failed", skill_id=str(skill_id),
                           file_path=file_path, error=str(exc))
            return None

    async def get_skill_versions(self, skill_id: UUID, tenant_id: UUID) -> list[dict]:
        """SELECT from skill_versions WHERE skill_id=$1."""
        rows = await self._pool.fetch(
            """
            SELECT id, skill_id, tenant_id, version, content, notes, created_at
            FROM skill_versions
            WHERE skill_id = $1 AND tenant_id = $2
            ORDER BY version DESC
            """,
            skill_id,
            tenant_id,
        )
        return [_row_to_dict(r) for r in rows]

    async def save_skill_version(
        self,
        skill_id: UUID,
        tenant_id: UUID,
        version: int,
        content: str,
        notes: str = "",
    ) -> None:
        """INSERT into skill_versions."""
        await self._pool.execute(
            """
            INSERT INTO skill_versions (id, skill_id, tenant_id, version, content, notes, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, now())
            """,
            uuid.uuid4(),
            skill_id,
            tenant_id,
            version,
            content,
            notes,
        )

    async def get_skill_version(
        self,
        skill_id: UUID,
        version: int,
        tenant_id: UUID,
    ) -> Optional[dict]:
        """SELECT specific version."""
        row = await self._pool.fetchrow(
            """
            SELECT id, skill_id, tenant_id, version, content, notes, created_at
            FROM skill_versions
            WHERE skill_id = $1 AND version = $2 AND tenant_id = $3
            """,
            skill_id,
            version,
            tenant_id,
        )
        return _row_to_dict(row) if row else None

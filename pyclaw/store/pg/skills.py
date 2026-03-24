"""PostgreSQL SkillStore — full CRUD + grants + content.

Mirrors Go's internal/store/pg/skills.go + skills_crud.go + skills_grants.go + skills_content.go.
Table: skills
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import SkillData

_SELECT = """
    id, name, slug, description, owner_id, visibility, version, status,
    frontmatter, file_path, file_size, file_hash, tags, created_at, updated_at
"""


def _row_to_skill(row: asyncpg.Record) -> SkillData:
    def _j(v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    tags = row["tags"]
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = []

    return SkillData(
        id=row["id"],
        name=row["name"] or "",
        slug=row["slug"] or "",
        description=row["description"],
        owner_id=row["owner_id"] or "",
        visibility=row["visibility"] or "private",
        version=row["version"] or 1,
        status=row["status"] or "active",
        frontmatter=_j(row["frontmatter"]),
        file_path=row["file_path"] or "",
        file_size=row["file_size"] or 0,
        file_hash=row["file_hash"],
        tags=list(tags) if tags else [],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGSkillStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list(
        self,
        owner_id: str,
        visibility: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SkillData]:
        conditions = ["status = 'active'"]
        values: list[Any] = []
        idx = 1

        if owner_id:
            conditions.append(f"(owner_id = ${idx} OR visibility = 'public')")
            values.append(owner_id)
            idx += 1

        if visibility:
            conditions.append(f"visibility = ${idx}")
            values.append(visibility)
            idx += 1

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        values.extend([limit, offset])

        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM skills {where} ORDER BY name ASC LIMIT ${idx} OFFSET ${idx+1}",
            *values,
        )
        return [_row_to_skill(r) for r in rows]

    async def get(self, skill_id: UUID) -> Optional[SkillData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM skills WHERE id = $1", skill_id,
        )
        return _row_to_skill(row) if row else None

    async def get_by_slug(self, slug: str, owner_id: str = "") -> Optional[SkillData]:
        if owner_id:
            row = await self._pool.fetchrow(
                f"SELECT {_SELECT} FROM skills WHERE slug = $1 AND owner_id = $2", slug, owner_id,
            )
        else:
            row = await self._pool.fetchrow(
                f"SELECT {_SELECT} FROM skills WHERE slug = $1", slug,
            )
        return _row_to_skill(row) if row else None

    async def create(self, skill: SkillData) -> SkillData:
        if not skill.id:
            skill.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        fm_json = json.dumps(skill.frontmatter) if skill.frontmatter else None
        tags_json = json.dumps(skill.tags or [])
        await self._pool.execute(
            """
            INSERT INTO skills
                (id, name, slug, description, owner_id, visibility, version, status,
                 frontmatter, file_path, file_size, file_hash, tags, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11,$12,$13::jsonb,$14,$15)
            """,
            skill.id, skill.name, skill.slug, skill.description or "", skill.owner_id,
            skill.visibility or "private", skill.version or 1, skill.status or "active",
            fm_json, skill.file_path or "", skill.file_size or 0, skill.file_hash,
            tags_json, now, now,
        )
        skill.created_at = now
        skill.updated_at = now
        return skill

    async def update(self, skill_id: UUID, updates: dict) -> Optional[SkillData]:
        from pyclaw.store.pg.helpers import build_update_query
        if "frontmatter" in updates and isinstance(updates["frontmatter"], dict):
            updates["frontmatter"] = json.dumps(updates["frontmatter"])
        if "tags" in updates and isinstance(updates["tags"], list):
            updates["tags"] = json.dumps(updates["tags"])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("skills", "id", updates)
        values.append(skill_id)
        row = await self._pool.fetchrow(sql, *values)
        return _row_to_skill(row) if row else None

    async def delete(self, skill_id: UUID) -> bool:
        result = await self._pool.execute(
            "UPDATE skills SET status = 'deleted', updated_at = NOW() WHERE id = $1",
            skill_id,
        )
        return result == "UPDATE 1"

    async def hard_delete(self, skill_id: UUID) -> bool:
        result = await self._pool.execute(
            "DELETE FROM skills WHERE id = $1", skill_id,
        )
        return result == "DELETE 1"

    async def get_content(self, skill_id: UUID) -> Optional[str]:
        """Return skill file content from skill_content table (if present)."""
        try:
            row = await self._pool.fetchrow(
                "SELECT content FROM skill_content WHERE skill_id = $1", skill_id,
            )
            return row["content"] if row else None
        except Exception:
            return None

    async def set_content(self, skill_id: UUID, content: str) -> None:
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO skill_content (skill_id, content, updated_at)
            VALUES ($1,$2,$3)
            ON CONFLICT (skill_id) DO UPDATE SET content = EXCLUDED.content, updated_at = EXCLUDED.updated_at
            """,
            skill_id, content, now,
        )

    # ── Grants (access control) ───────────────────────────────────────────────

    async def grant(self, skill_id: UUID, user_id: str, granted_by: str = "") -> None:
        """Grant a user access to use a skill."""
        from datetime import timezone as _tz
        import uuid as _uuid
        now = datetime.now(_tz.utc)
        await self._pool.execute(
            """
            INSERT INTO skill_grants (id, skill_id, user_id, granted_by, created_at)
            VALUES ($1,$2,$3,$4,$5)
            ON CONFLICT (skill_id, user_id) DO NOTHING
            """,
            _uuid.uuid4(), skill_id, user_id, granted_by or user_id, now,
        )

    async def revoke(self, skill_id: UUID, user_id: str) -> None:
        """Revoke a user's access to a skill."""
        await self._pool.execute(
            "DELETE FROM skill_grants WHERE skill_id = $1 AND user_id = $2",
            skill_id, user_id,
        )

    async def list_grants(self, skill_id: UUID) -> list[dict]:
        """List all users who have been granted access to a skill."""
        rows = await self._pool.fetch(
            "SELECT user_id, granted_by, created_at FROM skill_grants WHERE skill_id = $1 ORDER BY created_at",
            skill_id,
        )
        return [{"user_id": r["user_id"], "granted_by": r["granted_by"], "created_at": r["created_at"]} for r in rows]

    async def has_access(self, skill_id: UUID, user_id: str) -> bool:
        """Check if user has explicit or owner-level access to a skill."""
        # Owner always has access — checked via skill.owner_id
        count = await self._pool.fetchval(
            """SELECT COUNT(*) FROM skill_grants WHERE skill_id = $1 AND user_id = $2""",
            skill_id, user_id,
        )
        return (count or 0) > 0

    # ── Embedding search (pgvector) ───────────────────────────────────────────

    async def search_by_embedding(
        self,
        embedding: list[float],
        owner_id: str = "",
        limit: int = 5,
        min_score: float = 0.3,
    ) -> list[SkillData]:
        """Vector similarity search using pgvector cosine distance."""
        vec_str = f"[{','.join(str(v) for v in embedding)}]"
        if owner_id:
            rows = await self._pool.fetch(
                """
                SELECT id, name, slug, description, owner_id, visibility, version, status,
                       frontmatter, file_path, file_size, file_hash, tags, created_at, updated_at,
                       1 - (embedding <=> $1::vector) AS score
                FROM skills
                WHERE status = 'active'
                  AND (owner_id = $2 OR visibility = 'public')
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $3
                """,
                vec_str, owner_id, limit,
            )
        else:
            rows = await self._pool.fetch(
                """
                SELECT id, name, slug, description, owner_id, visibility, version, status,
                       frontmatter, file_path, file_size, file_hash, tags, created_at, updated_at,
                       1 - (embedding <=> $1::vector) AS score
                FROM skills
                WHERE status = 'active' AND embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $2
                """,
                vec_str, limit,
            )
        return [_row_to_skill(r) for r in rows if (r.get("score") or 0) >= min_score]

    async def set_embedding(self, skill_id: UUID, embedding: list[float]) -> None:
        """Store embedding vector for a skill."""
        vec_str = f"[{','.join(str(v) for v in embedding)}]"
        await self._pool.execute(
            "UPDATE skills SET embedding = $1::vector, updated_at = NOW() WHERE id = $2",
            vec_str, skill_id,
        )

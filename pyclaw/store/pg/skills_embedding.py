"""Skills embedding — pgvector and FTS search on skills."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.skills_embedding")


class SkillsEmbeddingMixin:
    """Mixin for skills embedding and BM25/FTS search operations."""

    async def update_skill_embedding(
        self,
        skill_id,
        embedding: list[float],
        tenant_id,
    ) -> None:
        """UPDATE skills SET embedding=$1 WHERE id=$2 AND tenant_id=$3."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                "UPDATE skills SET embedding=$1 WHERE id=$2 AND tenant_id=$3",
                embedding,
                str(skill_id),
                str(tenant_id),
            )

    async def search_skills_by_embedding(
        self,
        embedding: list[float],
        tenant_id,
        limit: int = 10,
    ) -> list[dict]:
        """Vector search on skills using pgvector."""
        try:
            async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
                rows = await conn.fetch(
                    """
                    SELECT id, name, description, content,
                           embedding <=> $1 AS distance
                    FROM skills
                    WHERE tenant_id = $2
                      AND enabled = TRUE
                      AND embedding IS NOT NULL
                    ORDER BY embedding <=> $1
                    LIMIT $3
                    """,
                    embedding,
                    str(tenant_id),
                    limit,
                )
                return [dict(r) for r in rows]
        except Exception as exc:
            logger.warning("skills embedding search unavailable", exc_info=exc)
            return []

    async def search_skills_bm25(
        self,
        query: str,
        tenant_id,
        limit: int = 10,
    ) -> list[dict]:
        """FTS search on skills description and name."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, name, description, content,
                       ts_rank(
                           to_tsvector('english', coalesce(name, '') || ' ' || coalesce(description, '')),
                           plainto_tsquery('english', $1)
                       ) AS rank
                FROM skills
                WHERE tenant_id = $2
                  AND enabled = TRUE
                  AND to_tsvector('english', coalesce(name, '') || ' ' || coalesce(description, ''))
                      @@ plainto_tsquery('english', $1)
                ORDER BY rank DESC
                LIMIT $3
                """,
                query,
                str(tenant_id),
                limit,
            )
            return [dict(r) for r in rows]

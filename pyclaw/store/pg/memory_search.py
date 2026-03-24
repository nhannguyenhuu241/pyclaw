"""Memory full-text + vector search.

Mirrors Go internal/store/pg/memory_search.go (simplified).
Mix into PGMemoryStore for search operations.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.memory_search")


def _row_to_dict(row: Any) -> dict:
    return dict(row)


class MemorySearchMixin:
    """Methods to mix into PGMemoryStore for full-text and vector search.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def fts_search(
        self,
        query: str,
        agent_id: UUID,
        user_id: str,
        tenant_id: UUID,
        limit: int = 10,
    ) -> list[dict]:
        """Full-text search on memory_chunks using pg tsvector.

        Returns list of {id, path, content, score}.
        """
        try:
            rows = await self._pool.fetch(
                """
                SELECT id, path, content,
                       ts_rank(to_tsvector('english', content),
                               plainto_tsquery('english', $1)) AS score
                FROM memory_chunks
                WHERE tenant_id = $4
                  AND agent_id = $2
                  AND user_id = $3
                  AND to_tsvector('english', content) @@ plainto_tsquery('english', $1)
                ORDER BY score DESC
                LIMIT $5
                """,
                query,
                agent_id,
                user_id,
                tenant_id,
                limit,
            )
            return [{"id": r["id"], "path": r["path"], "content": r["content"],
                     "score": float(r["score"])} for r in rows]
        except Exception as exc:
            logger.warning("memory_fts_search_failed", error=str(exc))
            return []

    async def vector_search(
        self,
        embedding: list[float],
        agent_id: UUID,
        user_id: str,
        tenant_id: UUID,
        limit: int = 10,
    ) -> list[dict]:
        """Vector similarity search using pgvector.

        Returns list of {id, path, content, score}.
        If pgvector not available, returns [].
        """
        try:
            # Convert embedding list to pgvector literal
            vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
            rows = await self._pool.fetch(
                """
                SELECT id, path, content,
                       1 - (embedding <=> $1::vector) AS score
                FROM memory_chunks
                WHERE tenant_id = $4
                  AND agent_id = $2
                  AND user_id = $3
                  AND embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $5
                """,
                vec_str,
                agent_id,
                user_id,
                tenant_id,
                limit,
            )
            return [{"id": r["id"], "path": r["path"], "content": r["content"],
                     "score": float(r["score"])} for r in rows]
        except Exception as exc:
            # pgvector not installed or embedding column missing — degrade gracefully
            logger.warning("memory_vector_search_failed", error=str(exc))
            return []

    async def hybrid_search(
        self,
        query: str,
        embedding: list[float] | None,
        agent_id: UUID,
        user_id: str,
        tenant_id: UUID,
        limit: int = 10,
    ) -> list[dict]:
        """Merge FTS and vector results with score weighting.

        FTS weight: 0.4, vector weight: 0.6.
        Deduplicates by id and returns top-N by combined score.
        """
        fts_results = await self.fts_search(query, agent_id, user_id, tenant_id, limit)

        vec_results: list[dict] = []
        if embedding:
            vec_results = await self.vector_search(embedding, agent_id, user_id, tenant_id, limit)

        # Normalize scores to [0, 1] then blend
        combined: dict[str, dict] = {}

        fts_max = max((r["score"] for r in fts_results), default=1.0) or 1.0
        for r in fts_results:
            rid = str(r["id"])
            combined[rid] = {**r, "score": 0.4 * (r["score"] / fts_max)}

        vec_max = max((r["score"] for r in vec_results), default=1.0) or 1.0
        for r in vec_results:
            rid = str(r["id"])
            vec_score = 0.6 * (r["score"] / vec_max)
            if rid in combined:
                combined[rid]["score"] += vec_score
            else:
                combined[rid] = {**r, "score": vec_score}

        sorted_results = sorted(combined.values(), key=lambda x: x["score"], reverse=True)
        return sorted_results[:limit]

"""KG embedding operations — pgvector similarity search on kg_entities."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.knowledge_graph_embedding")


class KGEmbeddingMixin:
    """Mixin for knowledge-graph pgvector embedding operations."""

    async def update_entity_embedding(
        self,
        entity_id,
        embedding: list[float],
        tenant_id,
    ) -> None:
        """UPDATE kg_entities SET embedding=$1 WHERE id=$2 AND tenant_id=$3."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                "UPDATE kg_entities SET embedding=$1 WHERE id=$2 AND tenant_id=$3",
                embedding,
                str(entity_id),
                str(tenant_id),
            )

    async def search_by_embedding(
        self,
        embedding: list[float],
        agent_id,
        user_id: str,
        tenant_id,
        limit: int = 10,
    ) -> list[dict]:
        """Vector search on kg_entities using pgvector <=> operator.

        Falls back to empty list if pgvector not available.
        """
        try:
            async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
                rows = await conn.fetch(
                    """
                    SELECT id, name, entity_type, properties,
                           embedding <=> $1 AS distance
                    FROM kg_entities
                    WHERE agent_id = $2
                      AND user_id = $3
                      AND tenant_id = $4
                      AND embedding IS NOT NULL
                    ORDER BY embedding <=> $1
                    LIMIT $5
                    """,
                    embedding,
                    str(agent_id),
                    user_id,
                    str(tenant_id),
                    limit,
                )
                return [dict(r) for r in rows]
        except Exception as exc:
            logger.warning("kg embedding search unavailable", exc_info=exc)
            return []

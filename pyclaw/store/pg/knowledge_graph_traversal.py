"""KG graph traversal — BFS neighbors, shortest path, subgraph extraction."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.knowledge_graph_traversal")


class KGTraversalMixin:
    """Mixin for knowledge-graph traversal operations."""

    async def get_neighbors(
        self,
        entity_id,
        agent_id,
        tenant_id,
        depth: int = 1,
        limit: int = 50,
    ) -> list[dict]:
        """BFS traversal of kg_relations to get entity neighbors."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                WITH RECURSIVE bfs AS (
                    SELECT from_entity_id, to_entity_id, relation_type, 1 AS depth
                    FROM kg_relations
                    WHERE (from_entity_id = $1 OR to_entity_id = $1)
                      AND agent_id = $2
                      AND tenant_id = $3

                    UNION

                    SELECT r.from_entity_id, r.to_entity_id, r.relation_type, b.depth + 1
                    FROM kg_relations r
                    JOIN bfs b
                      ON (r.from_entity_id = b.to_entity_id OR r.to_entity_id = b.from_entity_id)
                    WHERE b.depth < $4
                      AND r.agent_id = $2
                      AND r.tenant_id = $3
                )
                SELECT DISTINCT e.id, e.name, e.entity_type, e.properties
                FROM bfs
                JOIN kg_entities e
                  ON e.id IN (bfs.from_entity_id, bfs.to_entity_id)
                WHERE e.id != $1
                  AND e.agent_id = $2
                  AND e.tenant_id = $3
                LIMIT $5
                """,
                str(entity_id),
                str(agent_id),
                str(tenant_id),
                depth,
                limit,
            )
            return [dict(r) for r in rows]

    async def find_path(
        self,
        from_entity_id,
        to_entity_id,
        agent_id,
        tenant_id,
        max_depth: int = 4,
    ) -> list[dict]:
        """Find shortest path between two entities."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                WITH RECURSIVE path_search AS (
                    SELECT
                        from_entity_id,
                        to_entity_id,
                        relation_type,
                        ARRAY[from_entity_id, to_entity_id] AS path,
                        1 AS depth
                    FROM kg_relations
                    WHERE from_entity_id = $1
                      AND agent_id = $3
                      AND tenant_id = $4

                    UNION

                    SELECT
                        r.from_entity_id,
                        r.to_entity_id,
                        r.relation_type,
                        p.path || r.to_entity_id,
                        p.depth + 1
                    FROM kg_relations r
                    JOIN path_search p ON r.from_entity_id = p.to_entity_id
                    WHERE r.agent_id = $3
                      AND r.tenant_id = $4
                      AND p.depth < $5
                      AND NOT (r.to_entity_id = ANY(p.path))
                )
                SELECT path, depth
                FROM path_search
                WHERE to_entity_id = $2
                ORDER BY depth
                LIMIT 1
                """,
                str(from_entity_id),
                str(to_entity_id),
                str(agent_id),
                str(tenant_id),
                max_depth,
            )
            return [dict(r) for r in rows]

    async def get_subgraph(
        self,
        root_entity_id,
        agent_id,
        tenant_id,
        depth: int = 2,
    ) -> dict:
        """Get subgraph centered on an entity.

        Returns {"entities": [...], "relations": [...]}.
        """
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            entity_rows = await conn.fetch(
                """
                WITH RECURSIVE subgraph AS (
                    SELECT id, name, entity_type, properties, 0 AS depth
                    FROM kg_entities
                    WHERE id = $1
                      AND agent_id = $2
                      AND tenant_id = $3

                    UNION

                    SELECT e.id, e.name, e.entity_type, e.properties, s.depth + 1
                    FROM kg_entities e
                    JOIN kg_relations r
                      ON r.to_entity_id = e.id AND r.from_entity_id = s.id
                    JOIN subgraph s ON s.id = r.from_entity_id
                    WHERE e.agent_id = $2
                      AND e.tenant_id = $3
                      AND s.depth < $4
                )
                SELECT DISTINCT id, name, entity_type, properties FROM subgraph
                """,
                str(root_entity_id),
                str(agent_id),
                str(tenant_id),
                depth,
            )
            entity_ids = [str(r["id"]) for r in entity_rows]

            relation_rows: list = []
            if entity_ids:
                relation_rows = await conn.fetch(
                    """
                    SELECT id, from_entity_id, to_entity_id, relation_type, properties
                    FROM kg_relations
                    WHERE from_entity_id = ANY($1::text[])
                      AND to_entity_id = ANY($1::text[])
                      AND agent_id = $2
                      AND tenant_id = $3
                    """,
                    entity_ids,
                    str(agent_id),
                    str(tenant_id),
                )

            return {
                "entities": [dict(r) for r in entity_rows],
                "relations": [dict(r) for r in relation_rows],
            }

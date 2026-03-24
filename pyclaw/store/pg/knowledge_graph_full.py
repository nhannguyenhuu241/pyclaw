"""Knowledge graph store — embedding cache + traversal extensions.

Mirrors Go's internal/store/pg/knowledge_graph_embedding.go + knowledge_graph_traversal.go.
Extends the existing KGStore in pyclaw/knowledgegraph/store.py.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Optional
from uuid import UUID

from pyclaw.knowledgegraph.store import KGStore, KGNode, KGEdge
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.kg_full")


class KGStoreExtended(KGStore):
    """Extended knowledge graph store with embedding search and BFS traversal."""

    # ── Embedding support ─────────────────────────────────────────────────────

    async def set_node_embedding(self, node_id: UUID, embedding: list[float]) -> None:
        """Store embedding vector for a node."""
        vec_str = f"[{','.join(str(v) for v in embedding)}]"
        try:
            await self._pool.execute(
                "UPDATE kg_nodes SET embedding = $1::vector, updated_at = NOW() WHERE id = $2",
                vec_str, node_id,
            )
        except Exception as exc:
            logger.debug("kg_full.set_embedding_failed", error=str(exc))

    async def search_nodes_by_embedding(
        self,
        agent_id: UUID,
        embedding: list[float],
        limit: int = 10,
        min_score: float = 0.3,
    ) -> list[tuple[KGNode, float]]:
        """Vector similarity search for knowledge graph nodes."""
        vec_str = f"[{','.join(str(v) for v in embedding)}]"
        try:
            rows = await self._pool.fetch(
                """
                SELECT id, agent_id, label, name, properties, created_at,
                       1 - (embedding <=> $2::vector) AS score
                FROM kg_nodes
                WHERE agent_id = $1 AND embedding IS NOT NULL
                ORDER BY embedding <=> $2::vector
                LIMIT $3
                """,
                agent_id, vec_str, limit,
            )
            results = []
            for r in rows:
                score = float(r.get("score") or 0)
                if score >= min_score:
                    props = r["properties"]
                    if isinstance(props, str):
                        try:
                            props = json.loads(props)
                        except Exception:
                            props = {}
                    node = KGNode(
                        id=r["id"], agent_id=r["agent_id"],
                        label=r["label"], name=r["name"],
                        properties=props or {}, created_at=r["created_at"],
                    )
                    results.append((node, score))
            return results
        except Exception as exc:
            logger.debug("kg_full.search_embedding_failed", error=str(exc))
            return []

    # ── BFS traversal ─────────────────────────────────────────────────────────

    async def traverse(
        self,
        agent_id: UUID,
        start_node_id: UUID,
        max_depth: int = 3,
        relation: Optional[str] = None,
    ) -> dict[str, list]:
        """BFS traversal from a start node up to max_depth hops.

        Returns: {"nodes": [...], "edges": [...]}
        """
        visited_nodes: dict[str, KGNode] = {}
        edges: list[KGEdge] = []
        queue = [(start_node_id, 0)]
        visited_ids: set[str] = set()

        while queue:
            current_id, depth = queue.pop(0)
            current_str = str(current_id)
            if current_str in visited_ids or depth > max_depth:
                continue
            visited_ids.add(current_str)

            # Get node
            node = None
            try:
                rows = await self._pool.fetch(
                    "SELECT id, agent_id, label, name, properties, created_at FROM kg_nodes WHERE id = $1",
                    current_id,
                )
                if rows:
                    r = rows[0]
                    props = r["properties"]
                    if isinstance(props, str):
                        try:
                            props = json.loads(props)
                        except Exception:
                            props = {}
                    node = KGNode(
                        id=r["id"], agent_id=r["agent_id"],
                        label=r["label"], name=r["name"],
                        properties=props or {}, created_at=r["created_at"],
                    )
                    visited_nodes[current_str] = node
            except Exception:
                pass

            if depth >= max_depth:
                continue

            # Get outgoing edges
            neighbors = await self.get_neighbors(agent_id, current_id, relation=relation)
            for neighbor in neighbors:
                neighbor_str = str(neighbor.id)
                if neighbor_str not in visited_ids:
                    queue.append((neighbor.id, depth + 1))

        return {
            "nodes": [{"id": str(n.id), "label": n.label, "name": n.name} for n in visited_nodes.values()],
            "edge_count": len(edges),
        }

    # ── Bulk operations ───────────────────────────────────────────────────────

    async def bulk_upsert_nodes(self, agent_id: UUID, nodes: list[dict]) -> int:
        """Bulk upsert nodes. Returns count upserted."""
        count = 0
        for node_data in nodes:
            label = str(node_data.get("label") or "")
            name = str(node_data.get("name") or "")
            if label and name:
                await self.upsert_node(agent_id, label, name, node_data.get("properties"))
                count += 1
        return count

    async def delete_node(self, agent_id: UUID, node_id: UUID) -> None:
        """Delete a node and all its edges."""
        await self._pool.execute(
            "DELETE FROM kg_edges WHERE agent_id = $1 AND (source_id = $2 OR target_id = $2)",
            agent_id, node_id,
        )
        await self._pool.execute(
            "DELETE FROM kg_nodes WHERE agent_id = $1 AND id = $2",
            agent_id, node_id,
        )

    async def clear_agent_graph(self, agent_id: UUID) -> None:
        """Delete all nodes and edges for an agent."""
        await self._pool.execute("DELETE FROM kg_edges WHERE agent_id = $1", agent_id)
        await self._pool.execute("DELETE FROM kg_nodes WHERE agent_id = $1", agent_id)

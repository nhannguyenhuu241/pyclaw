"""Knowledge graph store — nodes, edges, traversal.

Mirrors Go's internal/knowledgegraph/.
Uses PostgreSQL tables: kg_nodes, kg_edges.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID


@dataclass
class KGNode:
    id: UUID
    agent_id: UUID
    label: str           # entity type: person, org, concept, etc.
    name: str            # entity name
    properties: dict = field(default_factory=dict)
    created_at: Optional[datetime] = None


@dataclass
class KGEdge:
    id: UUID
    agent_id: UUID
    source_id: UUID
    target_id: UUID
    relation: str        # e.g. "works_for", "located_in"
    properties: dict = field(default_factory=dict)
    created_at: Optional[datetime] = None


class KGStore:
    """PostgreSQL-backed knowledge graph storage."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def upsert_node(
        self,
        agent_id: UUID,
        label: str,
        name: str,
        properties: Optional[dict] = None,
    ) -> KGNode:
        now = datetime.now(timezone.utc)
        node_id = uuid.uuid4()
        props_json = json.dumps(properties or {})
        row = await self._pool.fetchrow(
            """
            INSERT INTO kg_nodes (id, agent_id, label, name, properties, created_at)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6)
            ON CONFLICT (agent_id, label, name) DO UPDATE
                SET properties = EXCLUDED.properties
            RETURNING id, agent_id, label, name, properties, created_at
            """,
            node_id, agent_id, label, name, props_json, now,
        )
        return KGNode(
            id=row["id"], agent_id=row["agent_id"],
            label=row["label"], name=row["name"],
            properties=json.loads(row["properties"] or "{}"),
            created_at=row["created_at"],
        )

    async def upsert_edge(
        self,
        agent_id: UUID,
        source_id: UUID,
        target_id: UUID,
        relation: str,
        properties: Optional[dict] = None,
    ) -> KGEdge:
        now = datetime.now(timezone.utc)
        edge_id = uuid.uuid4()
        props_json = json.dumps(properties or {})
        row = await self._pool.fetchrow(
            """
            INSERT INTO kg_edges (id, agent_id, source_id, target_id, relation, properties, created_at)
            VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
            ON CONFLICT (agent_id, source_id, target_id, relation) DO UPDATE
                SET properties = EXCLUDED.properties
            RETURNING id, agent_id, source_id, target_id, relation, properties, created_at
            """,
            edge_id, agent_id, source_id, target_id, relation, props_json, now,
        )
        return KGEdge(
            id=row["id"], agent_id=row["agent_id"],
            source_id=row["source_id"], target_id=row["target_id"],
            relation=row["relation"],
            properties=json.loads(row["properties"] or "{}"),
            created_at=row["created_at"],
        )

    async def find_node(
        self, agent_id: UUID, label: str, name: str
    ) -> Optional[KGNode]:
        row = await self._pool.fetchrow(
            "SELECT id, agent_id, label, name, properties, created_at FROM kg_nodes "
            "WHERE agent_id = $1 AND label = $2 AND name = $3",
            agent_id, label, name,
        )
        if not row:
            return None
        return KGNode(
            id=row["id"], agent_id=row["agent_id"],
            label=row["label"], name=row["name"],
            properties=json.loads(row["properties"] or "{}"),
            created_at=row["created_at"],
        )

    async def get_neighbors(
        self, agent_id: UUID, node_id: UUID, relation: Optional[str] = None, depth: int = 1
    ) -> list[KGNode]:
        """Get direct neighbors of a node (1-hop traversal)."""
        if relation:
            rows = await self._pool.fetch(
                """
                SELECT n.id, n.agent_id, n.label, n.name, n.properties, n.created_at
                FROM kg_nodes n
                JOIN kg_edges e ON (e.target_id = n.id OR e.source_id = n.id)
                WHERE n.agent_id = $1
                  AND (e.source_id = $2 OR e.target_id = $2)
                  AND e.relation = $3
                  AND n.id != $2
                LIMIT 50
                """,
                agent_id, node_id, relation,
            )
        else:
            rows = await self._pool.fetch(
                """
                SELECT n.id, n.agent_id, n.label, n.name, n.properties, n.created_at
                FROM kg_nodes n
                JOIN kg_edges e ON (e.target_id = n.id OR e.source_id = n.id)
                WHERE n.agent_id = $1
                  AND (e.source_id = $2 OR e.target_id = $2)
                  AND n.id != $2
                LIMIT 50
                """,
                agent_id, node_id,
            )
        return [
            KGNode(
                id=r["id"], agent_id=r["agent_id"],
                label=r["label"], name=r["name"],
                properties=json.loads(r["properties"] or "{}"),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def search_nodes(self, agent_id: UUID, query: str, limit: int = 10) -> list[KGNode]:
        """Full-text search on node names."""
        # Escape LIKE special chars to prevent wildcard injection and wrong results
        safe_query = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = await self._pool.fetch(
            """
            SELECT id, agent_id, label, name, properties, created_at
            FROM kg_nodes
            WHERE agent_id = $1 AND name ILIKE $2 ESCAPE '\\'
            ORDER BY name ASC
            LIMIT $3
            """,
            agent_id, f"%{safe_query}%", limit,
        )
        return [
            KGNode(
                id=r["id"], agent_id=r["agent_id"],
                label=r["label"], name=r["name"],
                properties=json.loads(r["properties"] or "{}"),
                created_at=r["created_at"],
            )
            for r in rows
        ]

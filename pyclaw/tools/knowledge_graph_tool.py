"""Knowledge graph tool — entity search and traversal.

Mirrors Go's internal/tools/knowledge_graph.go.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from pyclaw.tools.registry import ToolResult


class KnowledgeGraphTool:
    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "knowledge_graph"

    def tool_description(self) -> str:
        return "Search, create, and traverse the knowledge graph (entities and relationships)."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["search", "add_entity", "add_relation", "get_neighbors"],
                    "description": "Action to perform",
                },
                "query": {"type": "string", "description": "Search query (for 'search')"},
                "label": {"type": "string", "description": "Entity type label"},
                "name": {"type": "string", "description": "Entity name"},
                "source_id": {"type": "string", "description": "Source entity ID"},
                "target_id": {"type": "string", "description": "Target entity ID"},
                "relation": {"type": "string", "description": "Relationship type"},
                "node_id": {"type": "string", "description": "Node ID (for 'get_neighbors')"},
                "limit": {"type": "integer", "description": "Max results (default: 10)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.knowledgegraph.store import KGStore
        agent_id_str = str(context.get("agent_id") or "")
        if not agent_id_str:
            return ToolResult.error("agent context required")
        try:
            agent_id = UUID(agent_id_str)
        except ValueError:
            return ToolResult.error("invalid agent_id in context")

        store = KGStore(self._pool)
        action = str(arguments.get("action") or "search")
        limit = int(arguments.get("limit") or 10)

        try:
            if action == "search":
                query = str(arguments.get("query") or "")
                nodes = await store.search_nodes(agent_id, query, limit=limit)
                if not nodes:
                    return ToolResult.ok("No entities found.")
                lines = [f"Found {len(nodes)} entities:"]
                for n in nodes:
                    lines.append(f"- [{n.label}] {n.name} (id: {n.id})")
                return ToolResult.ok("\n".join(lines))

            elif action == "add_entity":
                label = str(arguments.get("label") or "")
                name = str(arguments.get("name") or "")
                if not label or not name:
                    return ToolResult.error("label and name required")
                node = await store.upsert_node(agent_id, label, name, arguments.get("properties"))
                return ToolResult.ok(f"Entity created: [{label}] {name} (id: {node.id})")

            elif action == "add_relation":
                source_id = UUID(str(arguments.get("source_id") or ""))
                target_id = UUID(str(arguments.get("target_id") or ""))
                relation = str(arguments.get("relation") or "")
                if not relation:
                    return ToolResult.error("relation required")
                edge = await store.upsert_edge(agent_id, source_id, target_id, relation)
                return ToolResult.ok(f"Relation created: {source_id} --[{relation}]--> {target_id}")

            elif action == "get_neighbors":
                node_id = UUID(str(arguments.get("node_id") or ""))
                relation = str(arguments.get("relation") or "") or None
                nodes = await store.get_neighbors(agent_id, node_id, relation=relation)
                if not nodes:
                    return ToolResult.ok("No neighbors found.")
                lines = [f"Neighbors of {node_id}:"]
                for n in nodes:
                    lines.append(f"- [{n.label}] {n.name}")
                return ToolResult.ok("\n".join(lines))

            else:
                return ToolResult.error(f"unknown action: {action}")
        except Exception as exc:
            return ToolResult.error(f"knowledge graph error: {exc}")

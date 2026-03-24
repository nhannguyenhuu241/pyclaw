"""PostgreSQL AgentStore implementation."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import AgentData

_SELECT_COLS = """
    id, agent_key, display_name, frontmatter, owner_id, provider, model,
    context_window, max_tool_iterations, workspace, restrict_to_workspace,
    tools_config, sandbox_config, subagents_config, memory_config,
    compaction_config, context_pruning, other_config,
    agent_type, is_default, status, created_at, updated_at
"""


def _row_to_agent(row: asyncpg.Record) -> AgentData:
    def _j(v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return v
        return v

    return AgentData(
        id=row["id"],
        agent_key=row["agent_key"] or "",
        display_name=row["display_name"] or "",
        frontmatter=row["frontmatter"],
        owner_id=row["owner_id"] or "",
        provider=row["provider"] or "",
        model=row["model"] or "",
        context_window=row["context_window"] or 200000,
        max_tool_iterations=row["max_tool_iterations"] or 20,
        workspace=row["workspace"] or ".",
        restrict_to_workspace=bool(row["restrict_to_workspace"]),
        tools_config=_j(row["tools_config"]),
        sandbox_config=_j(row["sandbox_config"]),
        subagents_config=_j(row["subagents_config"]),
        memory_config=_j(row["memory_config"]),
        compaction_config=_j(row["compaction_config"]),
        context_pruning=_j(row["context_pruning"]),
        other_config=_j(row["other_config"]),
        agent_type=row["agent_type"] or "open",
        is_default=bool(row["is_default"]),
        status=row["status"] or "active",
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGAgentStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list_all(self) -> list[AgentData]:
        """List all agents regardless of owner (admin use only)."""
        rows = await self._pool.fetch(
            f"SELECT {_SELECT_COLS} FROM agents WHERE deleted_at IS NULL ORDER BY created_at DESC"
        )
        return [_row_to_agent(r) for r in rows]

    async def list_accessible(self, user_id: str) -> list[AgentData]:
        """List agents accessible to a user (owned + shared + default)."""
        rows = await self._pool.fetch(
            f"""
            SELECT {_SELECT_COLS} FROM agents
            WHERE deleted_at IS NULL
              AND (
                owner_id = $1
                OR is_default = true
                OR EXISTS (
                    SELECT 1 FROM agent_shares
                    WHERE agent_id = agents.id AND user_id = $1
                )
              )
            ORDER BY created_at DESC
            """,
            user_id,
        )
        return [_row_to_agent(r) for r in rows]

    async def has_access(self, agent_id: UUID, user_id: str) -> bool:
        """Return True if user owns the agent, it is default, or has a share grant."""
        row = await self._pool.fetchrow(
            """
            SELECT 1 FROM agents
            WHERE id = $1
              AND deleted_at IS NULL
              AND (
                owner_id = $2
                OR is_default = true
                OR EXISTS (
                    SELECT 1 FROM agent_shares
                    WHERE agent_id = $1 AND user_id = $2
                )
              )
            """,
            agent_id,
            user_id,
        )
        return row is not None

    async def get_by_id(self, agent_id: UUID) -> Optional[AgentData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT_COLS} FROM agents WHERE id = $1 AND deleted_at IS NULL",
            agent_id,
        )
        return _row_to_agent(row) if row else None

    async def get_by_key(self, agent_key: str) -> Optional[AgentData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT_COLS} FROM agents WHERE agent_key = $1 AND deleted_at IS NULL",
            agent_key,
        )
        return _row_to_agent(row) if row else None

    async def create(self, agent: AgentData) -> AgentData:
        if not agent.id:
            agent.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        agent.created_at = now
        agent.updated_at = now

        def _js(v: Any) -> Optional[str]:
            if v is None:
                return None
            return json.dumps(v) if not isinstance(v, str) else v

        def _js_default(v: Any, default: str = "{}") -> str:
            if v is None:
                return default
            return json.dumps(v) if not isinstance(v, str) else v

        await self._pool.execute(
            """
            INSERT INTO agents (
                id, agent_key, display_name, frontmatter, owner_id, provider, model,
                context_window, max_tool_iterations, workspace, restrict_to_workspace,
                tools_config, sandbox_config, subagents_config, memory_config,
                compaction_config, context_pruning, other_config,
                agent_type, is_default, status, created_at, updated_at
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7,
                $8, $9, $10, $11,
                $12::jsonb, $13::jsonb, $14::jsonb, $15::jsonb,
                $16::jsonb, $17::jsonb, $18::jsonb,
                $19, $20, $21, $22, $23
            )
            """,
            agent.id,
            agent.agent_key,
            agent.display_name or None,
            agent.frontmatter,
            agent.owner_id,
            agent.provider,
            agent.model,
            agent.context_window,
            agent.max_tool_iterations,
            agent.workspace,
            agent.restrict_to_workspace,
            _js_default(agent.tools_config),
            _js(agent.sandbox_config),
            _js(agent.subagents_config),
            _js(agent.memory_config),
            _js(agent.compaction_config),
            _js(agent.context_pruning),
            _js_default(agent.other_config),
            agent.agent_type or "open",
            agent.is_default,
            agent.status or "active",
            now,
            now,
        )
        return agent

    async def update(self, agent_id: UUID, updates: dict) -> Optional[AgentData]:
        """Partial update — only provided fields are written."""
        allowed = {
            "display_name", "frontmatter", "provider", "model",
            "context_window", "max_tool_iterations", "workspace",
            "restrict_to_workspace", "tools_config", "sandbox_config",
            "subagents_config", "memory_config", "compaction_config",
            "context_pruning", "other_config", "agent_type", "is_default", "status",
        }
        json_fields = {
            "tools_config", "sandbox_config", "subagents_config", "memory_config",
            "compaction_config", "context_pruning", "other_config",
        }
        set_clauses = []
        values: list[Any] = []
        idx = 1
        for k, v in updates.items():
            if k not in allowed:
                continue
            col = k
            if k in json_fields:
                set_clauses.append(f"{col} = ${idx}::jsonb")
                values.append(json.dumps(v) if not isinstance(v, str) else v)
            else:
                set_clauses.append(f"{col} = ${idx}")
                values.append(v)
            idx += 1

        if not set_clauses:
            return await self.get_by_id(agent_id)

        set_clauses.append(f"updated_at = ${idx}")
        values.append(datetime.now(timezone.utc))
        idx += 1
        values.append(agent_id)

        await self._pool.execute(
            f"UPDATE agents SET {', '.join(set_clauses)} WHERE id = ${idx} AND deleted_at IS NULL",
            *values,
        )
        return await self.get_by_id(agent_id)

    async def delete(self, agent_id: UUID, owner_id: str) -> bool:
        result = await self._pool.execute(
            "UPDATE agents SET deleted_at = now() WHERE id = $1 AND owner_id = $2 AND deleted_at IS NULL",
            agent_id,
            owner_id,
        )
        return result == "UPDATE 1"

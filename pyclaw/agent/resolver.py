"""Agent resolver — loads agent config from PostgreSQL.

Mirrors Go internal/agent/resolver.go.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.resolver")

_SELECT = """
    id, agent_key, display_name, provider, model, max_tokens, temperature,
    workspace, agent_type, frontmatter, is_default, status, tenant_id,
    context_window, max_tool_iterations, tools_config
"""


@dataclass
class AgentConfig:
    id: UUID
    agent_key: str
    display_name: str
    provider: str
    model: str
    max_tokens: int = 4096
    temperature: float = 0.7
    max_tool_iterations: int = 20
    context_window: int = 200000
    workspace: str = ""
    agent_type: str = "open"   # "open" | "predefined"
    frontmatter: str = ""
    tools_config: Optional[dict] = None


def _row_to_agent_config(row: asyncpg.Record) -> AgentConfig:
    """Convert a DB row to AgentConfig, handling JSON fields safely."""

    def _parse_json(v: Any) -> Optional[dict]:
        if v is None:
            return None
        if isinstance(v, dict):
            return v
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return None
        return None

    frontmatter = row["frontmatter"] or ""
    if isinstance(frontmatter, dict):
        frontmatter = json.dumps(frontmatter)

    return AgentConfig(
        id=row["id"],
        agent_key=row["agent_key"] or "",
        display_name=row["display_name"] or "",
        provider=row["provider"] or "",
        model=row["model"] or "",
        max_tokens=int(row["max_tokens"] or 4096),
        temperature=float(row["temperature"] or 0.7),
        max_tool_iterations=int(row["max_tool_iterations"] or 20),
        context_window=int(row["context_window"] or 200000),
        workspace=row["workspace"] or "",
        agent_type=row["agent_type"] or "open",
        frontmatter=frontmatter,
        tools_config=_parse_json(row["tools_config"]),
    )


class AgentResolver:
    """Resolves agent configuration from the database.

    Config object is passed for future extension (e.g. default model fallback).
    """

    def __init__(self, pool: asyncpg.Pool, config: Any) -> None:
        self._pool = pool
        self._config = config

    async def resolve(self, agent_key: str, tenant_id: UUID) -> Optional[AgentConfig]:
        """Fetch an active agent by agent_key and tenant_id."""
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM agents "
            f"WHERE agent_key = $1 AND tenant_id = $2 AND status = 'active'",
            agent_key, tenant_id,
        )
        if row is None:
            logger.debug("agent_not_found", agent_key=agent_key, tenant=str(tenant_id))
            return None
        return _row_to_agent_config(row)

    async def resolve_default(self, tenant_id: UUID) -> Optional[AgentConfig]:
        """Fetch the tenant's default agent (is_default = true)."""
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM agents "
            f"WHERE tenant_id = $1 AND is_default = true AND status = 'active' "
            f"ORDER BY created_at ASC LIMIT 1",
            tenant_id,
        )
        if row is None:
            # Fall back to any active agent for this tenant
            row = await self._pool.fetchrow(
                f"SELECT {_SELECT} FROM agents "
                f"WHERE tenant_id = $1 AND status = 'active' "
                f"ORDER BY created_at ASC LIMIT 1",
                tenant_id,
            )
        if row is None:
            logger.debug("no_default_agent", tenant=str(tenant_id))
            return None
        return _row_to_agent_config(row)

    async def load_system_prompt(
        self,
        agent: AgentConfig,
        user_id: str = "",
    ) -> str:
        """Assemble the system prompt for an agent, optionally personalised for a user.

        For 'predefined' agents: reads shared frontmatter + per-user USER.md from DB.
        For 'open' agents: returns the frontmatter as-is.

        This is intentionally minimal — callers can augment via extra_system_prompt.
        """
        parts: list[str] = []

        if agent.frontmatter:
            parts.append(agent.frontmatter.strip())

        if agent.agent_type == "predefined" and user_id:
            # Attempt to load per-user context file (user_context_files table)
            try:
                row = await self._pool.fetchrow(
                    "SELECT content FROM user_context_files "
                    "WHERE agent_id = $1 AND user_id = $2 AND tenant_id = $3 "
                    "ORDER BY updated_at DESC LIMIT 1",
                    agent.id, user_id, agent.id,  # tenant_id resolved via agent.id guard
                )
                if row and row["content"]:
                    parts.append(row["content"].strip())
            except Exception as exc:
                # user_context_files may not exist in all deployments — non-fatal
                logger.debug("user_context_file_load_skipped", error=str(exc))

        return "\n\n".join(p for p in parts if p)

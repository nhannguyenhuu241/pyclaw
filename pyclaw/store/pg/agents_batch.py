"""PostgreSQL AgentBatchStore — batch operations on agents.

Mirrors Go's internal/store/pg/agents_batch.go + agents_context.go.
Tables: agents, agent_context_files, user_context_files
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import AgentData
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.agents_batch")


class PGAgentBatchStore:
    """Batch + context file operations for agents."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def bulk_list(self, agent_ids: list[UUID]) -> list[AgentData]:
        """Fetch multiple agents by IDs in one query."""
        if not agent_ids:
            return []
        from pyclaw.store.pg.agents import PGAgentStore, _row_to_agent
        placeholders = ", ".join(f"${i+1}" for i in range(len(agent_ids)))
        rows = await self._pool.fetch(
            f"""SELECT id, agent_key, name as display_name, frontmatter, owner_id, provider,
                       model, context_window, max_tool_iterations, workspace, restrict_to_workspace,
                       tools_config, sandbox_config, subagents_config, memory_config,
                       compaction_config, context_pruning, other_config, type as agent_type,
                       is_default, status, budget_monthly_cents, tenant_id, created_at, updated_at
                FROM agents WHERE id IN ({placeholders}) AND status != 'deleted'""",
            *agent_ids,
        )
        return [_row_to_agent(r) for r in rows]

    async def bulk_update_status(self, agent_ids: list[UUID], status: str) -> int:
        """Update status for multiple agents. Returns count updated."""
        if not agent_ids:
            return 0
        placeholders = ", ".join(f"${i+2}" for i in range(len(agent_ids)))
        now = datetime.now(timezone.utc)
        result = await self._pool.execute(
            f"UPDATE agents SET status = $1, updated_at = NOW() WHERE id IN ({placeholders})",
            status, *agent_ids,
        )
        return int(result.split(" ")[-1]) if result else 0

    # ── Agent context files ───────────────────────────────────────────────────

    async def list_context_files(self, agent_id: UUID) -> list[dict]:
        """List context files attached to an agent."""
        try:
            rows = await self._pool.fetch(
                """SELECT id, file_name, content, sort_order, created_at
                   FROM agent_context_files WHERE agent_id = $1
                   ORDER BY sort_order ASC, created_at ASC""",
                agent_id,
            )
            return [{"id": str(r["id"]), "file_name": r["file_name"],
                     "content": r["content"], "sort_order": r["sort_order"]} for r in rows]
        except Exception as exc:
            logger.warning("agents_batch.list_context_files_failed", error=str(exc))
            return []

    async def set_context_file(
        self, agent_id: UUID, file_name: str, content: str, sort_order: int = 0
    ) -> None:
        """Upsert a context file for an agent."""
        import uuid as _uuid
        now = datetime.now(timezone.utc)
        try:
            await self._pool.execute(
                """
                INSERT INTO agent_context_files
                    (id, agent_id, file_name, content, sort_order, created_at, updated_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT (agent_id, file_name) DO UPDATE SET
                    content = EXCLUDED.content,
                    sort_order = EXCLUDED.sort_order,
                    updated_at = EXCLUDED.updated_at
                """,
                _uuid.uuid4(), agent_id, file_name, content, sort_order, now, now,
            )
        except Exception as exc:
            logger.warning("agents_batch.set_context_file_failed", error=str(exc))

    async def delete_context_file(self, agent_id: UUID, file_name: str) -> None:
        """Delete a specific context file."""
        try:
            await self._pool.execute(
                "DELETE FROM agent_context_files WHERE agent_id = $1 AND file_name = $2",
                agent_id, file_name,
            )
        except Exception as exc:
            logger.warning("agents_batch.delete_context_file_failed", error=str(exc))

    async def list_user_context_files(self, agent_id: UUID, user_id: str) -> list[dict]:
        """List per-user context files."""
        try:
            rows = await self._pool.fetch(
                """SELECT id, file_name, content, sort_order, created_at
                   FROM user_context_files WHERE agent_id = $1 AND user_id = $2
                   ORDER BY sort_order ASC, created_at ASC""",
                agent_id, user_id,
            )
            return [{"id": str(r["id"]), "file_name": r["file_name"],
                     "content": r["content"]} for r in rows]
        except Exception as exc:
            logger.warning("agents_batch.list_user_context_files_failed", error=str(exc))
            return []

    async def set_user_context_file(
        self, agent_id: UUID, user_id: str, file_name: str, content: str
    ) -> None:
        """Upsert a per-user context file."""
        import uuid as _uuid
        now = datetime.now(timezone.utc)
        try:
            await self._pool.execute(
                """
                INSERT INTO user_context_files
                    (id, agent_id, user_id, file_name, content, created_at, updated_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT (agent_id, user_id, file_name) DO UPDATE SET
                    content = EXCLUDED.content, updated_at = EXCLUDED.updated_at
                """,
                _uuid.uuid4(), agent_id, user_id, file_name, content, now, now,
            )
        except Exception as exc:
            logger.warning("agents_batch.set_user_context_file_failed", error=str(exc))

"""Agent and user context file management.

Mirrors Go internal/store/pg/agents_context.go.
Mix into PGAgentStore for context file management.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("store.pg.agents_context")


def _row_to_dict(row: Any) -> dict:
    d = dict(row)
    for key in ("metadata",):
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except Exception:
                d[key] = {}
    return d


class AgentsContextMixin:
    """Mix into PGAgentStore for context file management.

    Expects self._pool to be an asyncpg.Pool.
    """

    async def get_agent_context_files(self, agent_id: UUID, tenant_id: UUID) -> list[dict]:
        """SELECT from agent_context_files WHERE agent_id=$1 AND tenant_id=$2."""
        rows = await self._pool.fetch(
            """
            SELECT agent_id, file_name, content
            FROM agent_context_files
            WHERE agent_id = $1 AND tenant_id = $2
            ORDER BY file_name
            """,
            agent_id,
            tenant_id,
        )
        return [dict(r) for r in rows]

    async def set_agent_context_file(
        self,
        agent_id: UUID,
        file_name: str,
        content: str,
        tenant_id: UUID,
    ) -> None:
        """UPSERT into agent_context_files ON CONFLICT (agent_id, file_name) DO UPDATE."""
        await self._pool.execute(
            """
            INSERT INTO agent_context_files (agent_id, file_name, content, tenant_id)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (agent_id, file_name)
            DO UPDATE SET content = EXCLUDED.content, updated_at = now()
            """,
            agent_id,
            file_name,
            content,
            tenant_id,
        )

    async def get_user_context_files(
        self,
        agent_id: UUID,
        user_id: str,
        tenant_id: UUID,
    ) -> list[dict]:
        """SELECT from user_context_files WHERE agent_id=$1 AND user_id=$2 AND tenant_id=$3."""
        rows = await self._pool.fetch(
            """
            SELECT agent_id, user_id, file_name, content, metadata
            FROM user_context_files
            WHERE agent_id = $1 AND user_id = $2 AND tenant_id = $3
            ORDER BY file_name
            """,
            agent_id,
            user_id,
            tenant_id,
        )
        return [_row_to_dict(r) for r in rows]

    async def set_user_context_file(
        self,
        agent_id: UUID,
        user_id: str,
        file_name: str,
        content: str,
        tenant_id: UUID,
    ) -> None:
        """UPSERT into user_context_files."""
        await self._pool.execute(
            """
            INSERT INTO user_context_files (agent_id, user_id, file_name, content, tenant_id)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (agent_id, user_id, file_name)
            DO UPDATE SET content = EXCLUDED.content, updated_at = now()
            """,
            agent_id,
            user_id,
            file_name,
            content,
            tenant_id,
        )

    async def delete_user_context_file(
        self,
        agent_id: UUID,
        user_id: str,
        file_name: str,
        tenant_id: UUID,
    ) -> bool:
        """DELETE FROM user_context_files. Returns True if a row was deleted."""
        result = await self._pool.execute(
            """
            DELETE FROM user_context_files
            WHERE agent_id = $1 AND user_id = $2 AND file_name = $3 AND tenant_id = $4
            """,
            agent_id,
            user_id,
            file_name,
            tenant_id,
        )
        return result == "DELETE 1"

    async def list_user_context_files(self, agent_id: UUID, user_id: str) -> list[dict]:
        """List files for user (cross-tenant)."""
        rows = await self._pool.fetch(
            """
            SELECT agent_id, user_id, file_name, content, metadata
            FROM user_context_files
            WHERE agent_id = $1 AND user_id = $2
            ORDER BY file_name
            """,
            agent_id,
            user_id,
        )
        return [_row_to_dict(r) for r in rows]

    async def update_user_metadata(
        self,
        agent_id: UUID,
        user_id: str,
        metadata: dict,
    ) -> None:
        """UPDATE user_context_files metadata (JSON merge) for all files of this user/agent."""
        await self._pool.execute(
            """
            UPDATE user_context_files
            SET metadata = COALESCE(metadata, '{}'::jsonb) || $3::jsonb,
                updated_at = now()
            WHERE agent_id = $1 AND user_id = $2
            """,
            agent_id,
            user_id,
            json.dumps(metadata),
        )

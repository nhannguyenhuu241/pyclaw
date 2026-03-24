"""Memory document store — mirrors Go internal/store/pg/memory_docs.go.

Table: memory_documents
Columns: id, agent_id, user_id, path, content, hash, tenant_id, created_at, updated_at
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.memory_docs")

_SELECT = """
    id, agent_id, user_id, path, content, hash, tenant_id, created_at, updated_at
"""


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _row_to_dict(row: asyncpg.Record) -> dict:
    return dict(row)


class PGMemoryDocStore:
    """PostgreSQL-backed memory document store."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert(
        self,
        agent_id: UUID,
        user_id: str,
        path: str,
        content: str,
        tenant_id: UUID,
    ) -> None:
        """Insert or update a memory document.

        Uses path + agent_id + tenant_id as the unique key.
        Hash is computed as md5(content).
        """
        doc_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        content_hash = _md5(content)
        await self._pool.execute(
            """
            INSERT INTO memory_documents
                (id, agent_id, user_id, path, content, hash, tenant_id, created_at, updated_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT (agent_id, path, tenant_id)
            DO UPDATE SET
                content    = EXCLUDED.content,
                hash       = EXCLUDED.hash,
                user_id    = EXCLUDED.user_id,
                updated_at = EXCLUDED.updated_at
            """,
            doc_id, agent_id, user_id, path, content, content_hash,
            tenant_id, now, now,
        )
        logger.debug("memory_doc_upserted", agent_id=str(agent_id), path=path)

    async def get(
        self,
        agent_id: UUID,
        path: str,
        tenant_id: UUID,
    ) -> Optional[dict]:
        """Fetch a single memory document by agent + path + tenant."""
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM memory_documents "
            f"WHERE agent_id = $1 AND path = $2 AND tenant_id = $3",
            agent_id, path, tenant_id,
        )
        return _row_to_dict(row) if row else None

    async def list(self, agent_id: UUID, tenant_id: UUID) -> list[dict]:
        """List all memory documents for an agent in a tenant."""
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM memory_documents "
            f"WHERE agent_id = $1 AND tenant_id = $2 "
            f"ORDER BY path ASC",
            agent_id, tenant_id,
        )
        return [_row_to_dict(r) for r in rows]

    async def delete(self, agent_id: UUID, path: str, tenant_id: UUID) -> bool:
        """Delete a memory document. Returns True if a row was removed."""
        result = await self._pool.execute(
            "DELETE FROM memory_documents WHERE agent_id = $1 AND path = $2 AND tenant_id = $3",
            agent_id, path, tenant_id,
        )
        return result == "DELETE 1"

    async def list_all_for_user(
        self,
        user_id: str,
        tenant_id: UUID,
        limit: int = 50,
    ) -> list[dict]:
        """List memory documents written by a specific user across all agents."""
        rows = await self._pool.fetch(
            f"SELECT {_SELECT} FROM memory_documents "
            f"WHERE user_id = $1 AND tenant_id = $2 "
            f"ORDER BY updated_at DESC LIMIT $3",
            user_id, tenant_id, limit,
        )
        return [_row_to_dict(r) for r in rows]

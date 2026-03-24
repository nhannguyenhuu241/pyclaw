"""Memory admin operations — bulk delete, stats, rebuild index.

Mirrors Go's internal/store/pg/memory_admin.go.
Admin-level operations on memory store (not user-visible tools).
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.memory_admin")


class PGMemoryAdminStore:
    """Admin-level memory store operations."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get_stats(self, agent_id: UUID, user_id: Optional[str] = None) -> dict:
        """Get memory usage statistics for an agent."""
        try:
            doc_count = await self._pool.fetchval(
                "SELECT COUNT(*) FROM memory_documents WHERE agent_id = $1",
                agent_id,
            ) or 0
            chunk_count = await self._pool.fetchval(
                "SELECT COUNT(*) FROM memory_chunks WHERE agent_id = $1",
                agent_id,
            ) or 0
            total_chars = await self._pool.fetchval(
                "SELECT COALESCE(SUM(LENGTH(text)), 0) FROM memory_chunks WHERE agent_id = $1",
                agent_id,
            ) or 0
            return {
                "agent_id": str(agent_id),
                "document_count": doc_count,
                "chunk_count": chunk_count,
                "total_chars": total_chars,
                "estimated_tokens": total_chars // 4,
            }
        except Exception as exc:
            logger.warning("memory_admin.stats_failed", error=str(exc))
            return {"agent_id": str(agent_id), "error": str(exc)}

    async def delete_all(self, agent_id: UUID, user_id: Optional[str] = None) -> int:
        """Delete all memory documents and chunks for an agent."""
        count = 0
        try:
            result = await self._pool.execute(
                "DELETE FROM memory_chunks WHERE agent_id = $1", agent_id,
            )
            count = int(result.split(" ")[-1]) if result else 0
            await self._pool.execute(
                "DELETE FROM memory_documents WHERE agent_id = $1", agent_id,
            )
        except Exception as exc:
            logger.warning("memory_admin.delete_all_failed", error=str(exc))
        return count

    async def delete_old(self, agent_id: UUID, older_than_days: int = 30) -> int:
        """Delete memory chunks older than N days."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
        try:
            result = await self._pool.execute(
                "DELETE FROM memory_chunks WHERE agent_id = $1 AND created_at < $2",
                agent_id, cutoff,
            )
            return int(result.split(" ")[-1]) if result else 0
        except Exception as exc:
            logger.warning("memory_admin.delete_old_failed", error=str(exc))
            return 0

    async def list_paths(self, agent_id: UUID, user_id: Optional[str] = None) -> list[str]:
        """List all memory document paths for an agent."""
        try:
            rows = await self._pool.fetch(
                "SELECT path FROM memory_documents WHERE agent_id = $1 ORDER BY path",
                agent_id,
            )
            return [r["path"] for r in rows]
        except Exception as exc:
            logger.warning("memory_admin.list_paths_failed", error=str(exc))
            return []

    async def search_full_text(
        self,
        agent_id: UUID,
        query: str,
        user_id: Optional[str] = None,
        limit: int = 10,
    ) -> list[dict]:
        """Full-text search across all memory chunks using tsvector."""
        try:
            rows = await self._pool.fetch(
                """
                SELECT path, text, ts_rank_cd(tsv, plainto_tsquery('simple', $3)) AS score
                FROM memory_chunks
                WHERE agent_id = $1
                  AND tsv @@ plainto_tsquery('simple', $3)
                ORDER BY score DESC
                LIMIT $2
                """,
                agent_id, limit, query,
            )
            return [{"path": r["path"], "text": r["text"][:500], "score": float(r["score"])} for r in rows]
        except Exception as exc:
            logger.debug("memory_admin.search_failed", error=str(exc))
            return []

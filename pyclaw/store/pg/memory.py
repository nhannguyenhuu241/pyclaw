"""PostgreSQL MemoryStore — pgvector + tsvector hybrid search.

Mirrors Go's store/pg/memory_docs.go + memory_search.go.
Vector search uses pgvector cosine similarity.
Text search uses PostgreSQL tsvector full-text (simple config, no stemming).
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import asyncpg


class MemoryChunk:
    def __init__(
        self,
        id: UUID,
        agent_id: UUID,
        user_id: Optional[str],
        document_id: Optional[UUID],
        path: str,
        start_line: int,
        end_line: int,
        text: str,
        hash: str,
        score: float = 0.0,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        self.id = id
        self.agent_id = agent_id
        self.user_id = user_id
        self.document_id = document_id
        self.path = path
        self.start_line = start_line
        self.end_line = end_line
        self.text = text
        self.hash = hash
        self.score = score
        self.created_at = created_at
        self.updated_at = updated_at


class MemoryDocument:
    def __init__(
        self,
        id: UUID,
        agent_id: UUID,
        user_id: Optional[str],
        path: str,
        content: str,
        hash: str,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        self.id = id
        self.agent_id = agent_id
        self.user_id = user_id
        self.path = path
        self.content = content
        self.hash = hash
        self.created_at = created_at
        self.updated_at = updated_at


class PGMemoryStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ── Documents ──────────────────────────────────────────────────────────────

    async def upsert_document(
        self,
        agent_id: UUID,
        user_id: Optional[str],
        path: str,
        content: str,
    ) -> MemoryDocument:
        h = hashlib.sha256(content.encode()).hexdigest()
        now = datetime.now(timezone.utc)
        doc_id = uuid.uuid4()

        row = await self._pool.fetchrow(
            """
            INSERT INTO memory_documents (id, agent_id, user_id, path, content, hash, created_at, updated_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT ON CONSTRAINT idx_memdoc_unique
            DO UPDATE SET content = EXCLUDED.content, hash = EXCLUDED.hash, updated_at = EXCLUDED.updated_at
            RETURNING id, agent_id, user_id, path, content, hash, created_at, updated_at
            """,
            doc_id, agent_id, user_id, path, content, h, now, now,
        )
        return MemoryDocument(
            id=row["id"], agent_id=row["agent_id"], user_id=row["user_id"],
            path=row["path"], content=row["content"], hash=row["hash"],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )

    async def get_document(self, agent_id: UUID, user_id: Optional[str], path: str) -> Optional[MemoryDocument]:
        row = await self._pool.fetchrow(
            """
            SELECT id, agent_id, user_id, path, content, hash, created_at, updated_at
            FROM memory_documents
            WHERE agent_id = $1
              AND COALESCE(user_id, '') = COALESCE($2, '')
              AND path = $3
            """,
            agent_id, user_id, path,
        )
        if not row:
            return None
        return MemoryDocument(
            id=row["id"], agent_id=row["agent_id"], user_id=row["user_id"],
            path=row["path"], content=row["content"], hash=row["hash"],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )

    async def delete_document(self, agent_id: UUID, user_id: Optional[str], path: str) -> bool:
        result = await self._pool.execute(
            """
            DELETE FROM memory_documents
            WHERE agent_id = $1
              AND COALESCE(user_id, '') = COALESCE($2, '')
              AND path = $3
            """,
            agent_id, user_id, path,
        )
        return result == "DELETE 1"

    # ── Chunks ─────────────────────────────────────────────────────────────────

    async def upsert_chunks(
        self,
        agent_id: UUID,
        user_id: Optional[str],
        document_id: Optional[UUID],
        path: str,
        chunks: list[dict],  # {text, start_line, end_line, embedding?}
    ) -> None:
        """Upsert text chunks. Embeddings are optional (set when available)."""
        now = datetime.now(timezone.utc)
        for chunk in chunks:
            text = chunk["text"]
            h = hashlib.sha256(text.encode()).hexdigest()
            embedding = chunk.get("embedding")
            embedding_str = f"[{','.join(str(v) for v in embedding)}]" if embedding else None

            await self._pool.execute(
                """
                INSERT INTO memory_chunks
                    (id, agent_id, document_id, user_id, path,
                     start_line, end_line, hash, text, embedding, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::vector, $11, $12)
                ON CONFLICT (id) DO NOTHING
                """,
                uuid.uuid4(), agent_id, document_id, user_id, path,
                chunk.get("start_line", 0), chunk.get("end_line", 0),
                h, text, embedding_str, now, now,
            )

    # ── Hybrid Search ──────────────────────────────────────────────────────────

    async def search_text(
        self,
        agent_id: UUID,
        user_id: Optional[str],
        query: str,
        limit: int = 6,
        min_score: float = 0.1,
    ) -> list[MemoryChunk]:
        """BM25 full-text search using tsvector. Returns ranked chunks."""
        rows = await self._pool.fetch(
            """
            SELECT id, agent_id, document_id, user_id, path, start_line, end_line, text, hash,
                   ts_rank_cd(tsv, plainto_tsquery('simple', $3)) AS score,
                   created_at, updated_at
            FROM memory_chunks
            WHERE agent_id = $1
              AND (user_id = $2 OR ($2 IS NULL AND user_id IS NULL) OR $2 = '')
              AND tsv @@ plainto_tsquery('simple', $3)
            ORDER BY score DESC
            LIMIT $4
            """,
            agent_id, user_id or None, query, limit,
        )
        chunks = []
        for r in rows:
            if r["score"] >= min_score:
                chunks.append(MemoryChunk(
                    id=r["id"], agent_id=r["agent_id"], user_id=r["user_id"],
                    document_id=r["document_id"], path=r["path"],
                    start_line=r["start_line"], end_line=r["end_line"],
                    text=r["text"], hash=r["hash"], score=r["score"],
                    created_at=r["created_at"], updated_at=r["updated_at"],
                ))
        return chunks

    async def search_vector(
        self,
        agent_id: UUID,
        user_id: Optional[str],
        embedding: list[float],
        limit: int = 6,
        min_score: float = 0.35,
    ) -> list[MemoryChunk]:
        """Vector cosine similarity search using pgvector."""
        embedding_str = f"[{','.join(str(v) for v in embedding)}]"
        rows = await self._pool.fetch(
            """
            SELECT id, agent_id, document_id, user_id, path, start_line, end_line, text, hash,
                   1 - (embedding <=> $3::vector) AS score,
                   created_at, updated_at
            FROM memory_chunks
            WHERE agent_id = $1
              AND (user_id = $2 OR ($2 IS NULL AND user_id IS NULL) OR $2 = '')
              AND embedding IS NOT NULL
            ORDER BY embedding <=> $3::vector
            LIMIT $4
            """,
            agent_id, user_id or None, embedding_str, limit,
        )
        chunks = []
        for r in rows:
            if r["score"] >= min_score:
                chunks.append(MemoryChunk(
                    id=r["id"], agent_id=r["agent_id"], user_id=r["user_id"],
                    document_id=r["document_id"], path=r["path"],
                    start_line=r["start_line"], end_line=r["end_line"],
                    text=r["text"], hash=r["hash"], score=r["score"],
                    created_at=r["created_at"], updated_at=r["updated_at"],
                ))
        return chunks

    async def list_documents(self, agent_id: UUID, user_id: Optional[str]) -> list[MemoryDocument]:
        rows = await self._pool.fetch(
            """
            SELECT id, agent_id, user_id, path, content, hash, created_at, updated_at
            FROM memory_documents
            WHERE agent_id = $1
              AND COALESCE(user_id, '') = COALESCE($2, '')
            ORDER BY path ASC
            """,
            agent_id, user_id or None,
        )
        return [
            MemoryDocument(
                id=r["id"], agent_id=r["agent_id"], user_id=r["user_id"],
                path=r["path"], content=r["content"], hash=r["hash"],
                created_at=r["created_at"], updated_at=r["updated_at"],
            )
            for r in rows
        ]

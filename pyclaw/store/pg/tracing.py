"""PostgreSQL TraceStore — LLM call trace insert/list.

Mirrors Go's internal/store/pg/tracing.go.
Table: llm_traces
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import TraceData


def _row_to_trace(row: asyncpg.Record) -> TraceData:
    meta = row["metadata"]
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return TraceData(
        id=row["id"],
        session_key=row["session_key"] or "",
        agent_id=row["agent_id"],
        run_id=row["run_id"] or "",
        provider=row["provider"] or "",
        model=row["model"] or "",
        input_tokens=row["input_tokens"] or 0,
        output_tokens=row["output_tokens"] or 0,
        cache_read_tokens=row["cache_read_tokens"] or 0,
        cache_create_tokens=row["cache_create_tokens"] or 0,
        thinking_tokens=row.get("thinking_tokens") or 0,
        cost=float(row["cost"] or 0),
        duration_ms=row["duration_ms"] or 0,
        error=row["error"] or "",
        metadata=meta,
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
    )


class PGTraceStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, trace: TraceData) -> None:
        if not trace.id:
            trace.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        meta_json = json.dumps(trace.metadata or {})
        await self._pool.execute(
            """
            INSERT INTO llm_traces
                (id, session_key, agent_id, run_id, provider, model,
                 input_tokens, output_tokens, cache_read_tokens, cache_create_tokens,
                 thinking_tokens, cost, duration_ms, error, metadata,
                 tenant_id, created_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15::jsonb,$16,$17)
            ON CONFLICT DO NOTHING
            """,
            trace.id, trace.session_key, trace.agent_id, trace.run_id or "",
            trace.provider, trace.model,
            trace.input_tokens, trace.output_tokens,
            trace.cache_read_tokens, trace.cache_create_tokens,
            trace.thinking_tokens, trace.cost, trace.duration_ms, trace.error or "",
            meta_json, trace.tenant_id, now,
        )

    async def list(
        self,
        agent_id: Optional[UUID] = None,
        session_key: str = "",
        tenant_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TraceData]:
        conditions: list[str] = []
        args: list = []
        idx = 1
        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if agent_id:
            conditions.append(f"agent_id = ${idx}")
            args.append(agent_id)
            idx += 1
        if session_key:
            conditions.append(f"session_key = ${idx}")
            args.append(session_key)
            idx += 1
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        args.extend([limit, offset])
        rows = await self._pool.fetch(
            f"""SELECT id, session_key, agent_id, run_id, provider, model,
                       input_tokens, output_tokens, cache_read_tokens, cache_create_tokens,
                       COALESCE(thinking_tokens, 0) AS thinking_tokens,
                       cost, duration_ms, COALESCE(error,'') AS error, metadata,
                       tenant_id, created_at
                FROM llm_traces {where}
                ORDER BY created_at DESC
                LIMIT ${idx} OFFSET ${idx+1}""",
            *args,
        )
        return [_row_to_trace(r) for r in rows]

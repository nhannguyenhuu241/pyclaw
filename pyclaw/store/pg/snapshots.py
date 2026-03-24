"""PostgreSQL UsageSnapshotStore — usage metrics timeseries.

Mirrors Go's internal/store/pg/snapshot.go.
Table: usage_snapshots
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import UsageSnapshotData

_MAX_BATCH = 3000


class PGUsageSnapshotStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert(
        self, snapshots: list[UsageSnapshotData], tenant_id: Optional[UUID] = None,
    ) -> None:
        if not snapshots:
            return
        # Batch to avoid parameter limit
        for start in range(0, len(snapshots), _MAX_BATCH):
            batch = snapshots[start:start + _MAX_BATCH]
            await self._upsert_batch(batch, tenant_id)

    async def _upsert_batch(
        self, snapshots: list[UsageSnapshotData], tenant_id: Optional[UUID],
    ) -> None:
        records = [
            (
                s.bucket_hour, s.agent_id, s.provider or "", s.model or "", s.channel or "",
                s.input_tokens, s.output_tokens, s.cache_read_tokens,
                s.cache_create_tokens, s.thinking_tokens,
                s.total_cost, s.request_count, s.llm_call_count, s.tool_call_count,
                s.error_count, s.unique_users, s.avg_duration_ms,
                s.memory_docs, s.memory_chunks, s.kg_entities, s.kg_relations,
                tenant_id or s.tenant_id,
            )
            for s in snapshots
        ]
        await self._pool.executemany(
            """
            INSERT INTO usage_snapshots (
                bucket_hour, agent_id, provider, model, channel,
                input_tokens, output_tokens, cache_read_tokens, cache_create_tokens, thinking_tokens,
                total_cost, request_count, llm_call_count, tool_call_count,
                error_count, unique_users, avg_duration_ms,
                memory_docs, memory_chunks, kg_entities, kg_relations, tenant_id
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22)
            ON CONFLICT (bucket_hour, COALESCE(agent_id,'00000000-0000-0000-0000-000000000000'), provider, model, channel, tenant_id)
            DO UPDATE SET
                input_tokens = EXCLUDED.input_tokens,
                output_tokens = EXCLUDED.output_tokens,
                cache_read_tokens = EXCLUDED.cache_read_tokens,
                cache_create_tokens = EXCLUDED.cache_create_tokens,
                thinking_tokens = EXCLUDED.thinking_tokens,
                total_cost = EXCLUDED.total_cost,
                request_count = EXCLUDED.request_count,
                llm_call_count = EXCLUDED.llm_call_count,
                tool_call_count = EXCLUDED.tool_call_count,
                error_count = EXCLUDED.error_count,
                unique_users = EXCLUDED.unique_users,
                avg_duration_ms = EXCLUDED.avg_duration_ms,
                memory_docs = EXCLUDED.memory_docs,
                memory_chunks = EXCLUDED.memory_chunks,
                kg_entities = EXCLUDED.kg_entities,
                kg_relations = EXCLUDED.kg_relations
            """,
            records,
        )

    async def get_time_series(
        self,
        from_dt: Optional[datetime] = None,
        to_dt: Optional[datetime] = None,
        group_by: str = "hour",
        tenant_id: Optional[UUID] = None,
        agent_id: Optional[UUID] = None,
    ) -> list[dict]:
        bucket_expr = "date_trunc('day', bucket_hour)" if group_by == "day" else "bucket_hour"
        conditions: list[str] = []
        args: list = []
        idx = 1
        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if from_dt:
            conditions.append(f"bucket_hour >= ${idx}")
            args.append(from_dt)
            idx += 1
        if to_dt:
            conditions.append(f"bucket_hour < ${idx}")
            args.append(to_dt)
            idx += 1
        if agent_id:
            conditions.append(f"agent_id = ${idx}")
            args.append(agent_id)
            idx += 1
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = await self._pool.fetch(
            f"""SELECT {bucket_expr} AS bucket_time,
                SUM(input_tokens) AS input_tokens,
                SUM(output_tokens) AS output_tokens,
                SUM(total_cost) AS total_cost,
                SUM(request_count) AS request_count,
                SUM(llm_call_count) AS llm_call_count,
                SUM(tool_call_count) AS tool_call_count,
                SUM(error_count) AS error_count
                FROM usage_snapshots {where}
                GROUP BY bucket_time ORDER BY bucket_time""",
            *args,
        )
        return [dict(r) for r in rows]

    async def get_breakdown(
        self,
        from_dt: Optional[datetime] = None,
        to_dt: Optional[datetime] = None,
        group_by: str = "provider",
        tenant_id: Optional["UUID"] = None,
    ) -> list[dict]:
        """Breakdown by provider, model, channel, or agent."""
        valid_groups = {"provider", "model", "channel", "agent_id"}
        group_col = group_by if group_by in valid_groups else "provider"

        conditions: list[str] = []
        args: list = []
        idx = 1
        if tenant_id:
            conditions.append(f"tenant_id = ${idx}")
            args.append(tenant_id)
            idx += 1
        if from_dt:
            conditions.append(f"bucket_hour >= ${idx}")
            args.append(from_dt)
            idx += 1
        if to_dt:
            conditions.append(f"bucket_hour < ${idx}")
            args.append(to_dt)
            idx += 1

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        # Add non-null filter for the group column
        not_null_filter = f"({group_col} IS NOT NULL AND {group_col}::text != '')"
        if where:
            full_where = where + f" AND {not_null_filter}"
        else:
            full_where = f"WHERE {not_null_filter}"
        rows = await self._pool.fetch(
            f"""SELECT {group_col} AS key,
                SUM(input_tokens) AS input_tokens,
                SUM(output_tokens) AS output_tokens,
                SUM(total_cost) AS total_cost,
                SUM(request_count) AS request_count,
                SUM(llm_call_count) AS llm_call_count,
                SUM(tool_call_count) AS tool_call_count,
                SUM(error_count) AS error_count
                FROM usage_snapshots {full_where}
                GROUP BY {group_col}
                ORDER BY total_cost DESC""",
            *args,
        )
        return [dict(r) for r in rows]

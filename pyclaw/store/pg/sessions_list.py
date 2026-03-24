"""Session listing mixin — mirrors Go internal/store/pg/sessions_list.go.

Provides list_sessions, count_by_agent, and list_active (from in-memory cache).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.sessions_list")


@dataclass
class SessionListOpts:
    agent_id: str = ""
    channel: str = ""
    user_id: str = ""
    tenant_id: Optional[UUID] = None
    limit: int = 50
    offset: int = 0
    order_by: str = "updated_at"
    desc: bool = True


def _row_to_dict(row: asyncpg.Record) -> dict:
    return dict(row)


class SessionListMixin:
    """Mixin that provides session listing operations.

    Requires self._pool: asyncpg.Pool and self._active: dict (in-memory cache).
    """

    _pool: asyncpg.Pool
    _active: dict  # session_key -> dict

    async def list_sessions(
        self,
        tenant_id: UUID,
        opts: SessionListOpts,
    ) -> tuple[list[dict], int]:
        """Return (rows, total_count) for sessions matching opts.

        session_key format: agent:{agentID}:{channel}:{userID}
        agent_id filter uses LIKE 'agent:{agentID}:%'.
        """
        conditions: list[str] = ["tenant_id = $1"]
        values: list[Any] = [tenant_id]
        idx = 2

        if opts.agent_id:
            conditions.append(f"session_key LIKE ${idx}")
            values.append(f"agent:{opts.agent_id}:%")
            idx += 1

        if opts.channel:
            # session_key format: agent:{agentID}:{channel}:{userID}
            conditions.append(f"session_key LIKE ${idx}")
            values.append(f"agent:%:{opts.channel}:%")
            idx += 1

        if opts.user_id:
            conditions.append(f"user_id = ${idx}")
            values.append(opts.user_id)
            idx += 1

        where = "WHERE " + " AND ".join(conditions)

        # Validate order_by to prevent injection (whitelist only)
        order_col = "updated_at" if opts.order_by not in ("updated_at", "created_at") else opts.order_by
        direction = "DESC" if opts.desc else "ASC"

        count_sql = f"SELECT COUNT(*) FROM sessions {where}"
        total: int = await self._pool.fetchval(count_sql, *values) or 0

        list_sql = (
            f"SELECT id, session_key, user_id, channel, label, provider, model, "
            f"input_tokens, output_tokens, compaction_count, spawn_depth, "
            f"spawned_by, created_at, updated_at "
            f"FROM sessions {where} "
            f"ORDER BY {order_col} {direction} "
            f"LIMIT ${idx} OFFSET ${idx + 1}"
        )
        values.extend([opts.limit, opts.offset])
        rows = await self._pool.fetch(list_sql, *values)
        return [_row_to_dict(r) for r in rows], total

    async def count_by_agent(self, agent_id: str, tenant_id: UUID) -> int:
        """Count sessions for an agent within a tenant."""
        count = await self._pool.fetchval(
            "SELECT COUNT(*) FROM sessions WHERE session_key LIKE $1 AND tenant_id = $2",
            f"agent:{agent_id}:%",
            tenant_id,
        )
        return count or 0

    def list_active(self, agent_id: str) -> list[dict]:
        """Return active sessions from in-memory cache for the given agent_id.

        Filters by session_key prefix 'agent:{agent_id}:'.
        Callers must ensure self._active is maintained by the session manager.
        """
        prefix = f"agent:{agent_id}:"
        result: list[dict] = []
        active = getattr(self, "_active", {})
        for key, info in active.items():
            if key.startswith(prefix):
                result.append(info if isinstance(info, dict) else {"session_key": key})
        return result

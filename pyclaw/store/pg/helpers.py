"""Store helpers — mirrors Go's store/pg/helpers.go.

build_update_query() builds a parameterized UPDATE SET clause dynamically,
equivalent to Go's execMapUpdate() helper.
"""
from __future__ import annotations

import json
from typing import Any

import asyncpg

# Fields that must be cast to ::jsonb in UPDATE statements
_JSONB_FIELDS = {
    "tools_config", "sandbox_config", "subagents_config", "memory_config",
    "compaction_config", "context_pruning", "other_config", "settings",
    "frontmatter", "metadata",
}


def build_update_query(
    table: str,
    where_col: str,
    updates: dict[str, Any],
    extra_set: dict[str, Any] | None = None,
) -> tuple[str, list[Any]]:
    """Build a parameterized UPDATE query.

    Returns (sql, values) where sql uses $1..$N params and values is the list of args.
    The WHERE param is always last.

    Example:
        sql, vals = build_update_query("agents", "id", {"display_name": "foo"})
        # sql = "UPDATE agents SET display_name = $1, updated_at = $2 WHERE id = $3"
    """
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)

    all_updates = {**updates, **(extra_set or {})}
    all_updates["updated_at"] = now

    set_clauses: list[str] = []
    values: list[Any] = []
    idx = 1

    for col, val in all_updates.items():
        if col in _JSONB_FIELDS:
            set_clauses.append(f"{col} = ${idx}::jsonb")
            values.append(json.dumps(val) if not isinstance(val, str) else val)
        else:
            set_clauses.append(f"{col} = ${idx}")
            values.append(val)
        idx += 1

    # WHERE clause comes last
    sql = f"UPDATE {table} SET {', '.join(set_clauses)} WHERE {where_col} = ${idx} RETURNING *"
    return sql, values


class Transaction:
    """Async context manager for asyncpg transactions."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._conn: asyncpg.Connection | None = None
        self._tx = None

    async def __aenter__(self) -> asyncpg.Connection:
        self._conn = await self._pool.acquire()
        self._tx = self._conn.transaction()
        await self._tx.start()
        return self._conn

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        try:
            if exc_type is None:
                await self._tx.commit()
            else:
                await self._tx.rollback()
        finally:
            if self._conn:
                await self._pool.release(self._conn)
        return False  # never suppress exceptions

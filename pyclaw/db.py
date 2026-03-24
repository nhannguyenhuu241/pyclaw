"""asyncpg connection pool — singleton, shared across the app."""
from __future__ import annotations

from typing import Optional

import asyncpg

from pyclaw.config import get as get_config

_pool: Optional[asyncpg.Pool] = None


async def init() -> asyncpg.Pool:
    """Initialize the global connection pool. Called once at startup."""
    global _pool
    if _pool is not None:
        return _pool

    cfg = get_config()
    if not cfg.database.postgres_dsn:
        raise RuntimeError("GOCLAW_POSTGRES_DSN is not set")

    _pool = await asyncpg.create_pool(
        cfg.database.postgres_dsn,
        min_size=2,
        max_size=20,
        command_timeout=30,
        init=_init_conn,
    )
    return _pool


async def _init_conn(conn: asyncpg.Connection) -> None:
    """Per-connection initialization: register pgvector codec if extension present."""
    await conn.set_type_codec(
        "json",
        encoder=lambda v: v,
        decoder=lambda v: v,
        schema="pg_catalog",
        format="text",
    )
    await conn.set_type_codec(
        "jsonb",
        encoder=lambda v: v,
        decoder=lambda v: v,
        schema="pg_catalog",
        format="text",
    )


async def close() -> None:
    """Close the global pool. Called on shutdown."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


def get() -> asyncpg.Pool:
    """Return the pool; raises if not yet initialized."""
    if _pool is None:
        raise RuntimeError("DB pool not initialized — call db.init() first")
    return _pool

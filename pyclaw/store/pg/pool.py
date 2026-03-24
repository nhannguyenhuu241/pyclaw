"""asyncpg connection pool factory — mirrors Go internal/store/pg/pool.go."""
from __future__ import annotations

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.pool")


async def create_pool(
    dsn: str,
    min_size: int = 2,
    max_size: int = 25,
) -> asyncpg.Pool:
    """Create and return an asyncpg connection pool.

    Args:
        dsn: PostgreSQL DSN (e.g. ``postgresql://user:pass@host/db``).
        min_size: Minimum number of connections to maintain.
        max_size: Maximum number of connections in the pool.

    Returns:
        An open :class:`asyncpg.Pool` instance.
    """
    pool = await asyncpg.create_pool(
        dsn=dsn,
        min_size=min_size,
        max_size=max_size,
    )
    logger.info(
        "pg pool created",
        extra={"min_size": min_size, "max_size": max_size},
    )
    return pool  # type: ignore[return-value]

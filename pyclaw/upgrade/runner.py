"""Migration runner stub."""
from __future__ import annotations
import logging

logger = logging.getLogger("pyclaw.upgrade.runner")


async def run_migrations(pool, migrations_dir: str = "") -> int:
    """Run pending migrations. Returns count of migrations applied."""
    logger.info("migration runner: use 'alembic upgrade head' or psql migrations/")
    return 0

"""Schema version validator.

Mirrors Go's internal/upgrade/version.go + checker.go.
Checks that the PostgreSQL DB schema version matches the required version
before accepting connections. Prevents running pyclaw against an outdated schema.
"""
from __future__ import annotations

import sys
from typing import Any

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.upgrade")

# Must match the latest migration number in migrations/
REQUIRED_SCHEMA_VERSION = 28


async def check_schema(pool: Any) -> tuple[bool, int, int]:
    """Check DB schema version.

    Returns (ok, current_version, required_version).
    ok=True means current_version >= required_version.
    ok=False on error (table missing, etc.) — treated as unknown, not blocking.
    """
    try:
        row = await pool.fetchrow(
            "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1"
        )
        if not row:
            logger.warning("upgrade.no_migrations_found")
            return False, 0, REQUIRED_SCHEMA_VERSION
        current = int(row["version"])
        ok = current >= REQUIRED_SCHEMA_VERSION
        return ok, current, REQUIRED_SCHEMA_VERSION
    except Exception as exc:
        logger.warning("upgrade.check_failed", error=str(exc))
        return True, -1, REQUIRED_SCHEMA_VERSION  # unknown — don't block


async def validate_or_exit(pool: Any) -> None:
    """Validate schema version. Exit process if mismatch.

    Called during startup before accepting connections.
    """
    ok, current, required = await check_schema(pool)
    if current == -1:
        logger.warning("upgrade.schema_version_unknown",
                       hint="Could not read schema_migrations table — proceeding")
        return
    if not ok:
        logger.error(
            "upgrade.schema_version_mismatch",
            current=current, required=required,
            hint=f"Run: ./goclaw migrate up (or use pyclaw migrate)",
        )
        sys.exit(1)
    logger.info("upgrade.schema_ok", version=current)

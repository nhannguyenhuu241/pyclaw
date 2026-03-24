"""Schema version checker — mirrors Go internal/upgrade/checker.go."""
from __future__ import annotations
import logging

logger = logging.getLogger("pyclaw.upgrade.checker")


async def check_required_version(pool, required: int) -> tuple[bool, int]:
    """Check if DB schema meets required version. Returns (ok, current_version)."""
    from pyclaw.upgrade.schema import get_schema_version
    current = await get_schema_version(pool)
    if current < required:
        logger.warning("schema version %d < required %d", current, required)
    return current >= required, current


async def assert_schema_version(pool, required: int) -> None:
    """Raise RuntimeError if schema version is insufficient."""
    ok, current = await check_required_version(pool, required)
    if not ok:
        raise RuntimeError(
            f"database schema version {current} is too old; "
            f"required {required} — run migrations first"
        )


__all__ = ["check_required_version", "assert_schema_version"]

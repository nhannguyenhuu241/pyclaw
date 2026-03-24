"""Schema version tracking — mirrors Go internal/upgrade/."""
from __future__ import annotations

REQUIRED_SCHEMA_VERSION = 47  # Keep in sync with latest migration


async def get_schema_version(pool) -> int:
    """Get current DB schema version."""
    try:
        row = await pool.fetchrow(
            "SELECT version FROM schema_versions ORDER BY version DESC LIMIT 1"
        )
        return row["version"] if row else 0
    except Exception:
        return 0


async def check_schema_version(pool) -> tuple[bool, int, int]:
    """Check if schema is up to date. Returns (ok, current, required)."""
    current = await get_schema_version(pool)
    return current >= REQUIRED_SCHEMA_VERSION, current, REQUIRED_SCHEMA_VERSION

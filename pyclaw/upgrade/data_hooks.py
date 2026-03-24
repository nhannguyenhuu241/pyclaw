"""Upgrade data hooks — runs data migrations after schema upgrades."""
from __future__ import annotations
import logging
from typing import Callable

logger = logging.getLogger("pyclaw.upgrade.data_hooks")

_hooks: list[tuple[int, Callable]] = []


def register_hook(version: int, fn: Callable) -> None:
    """Register a data migration hook for a specific schema version."""
    _hooks.append((version, fn))


async def run_hooks_for_version(pool, from_version: int, to_version: int) -> int:
    """Run data hooks for versions between from_version and to_version."""
    count = 0
    for version, fn in sorted(_hooks, key=lambda x: x[0]):
        if from_version < version <= to_version:
            try:
                await fn(pool)
                count += 1
                logger.info("data hook ran for version %d", version)
            except Exception as exc:
                logger.error("data hook failed for version %d: %s", version, exc)
    return count


__all__ = ["register_hook", "run_hooks_for_version"]

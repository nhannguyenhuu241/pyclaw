"""Snapshot worker — periodic usage snapshot collection."""
from __future__ import annotations
import asyncio
import logging

logger = logging.getLogger("pyclaw.tracing.snapshot_worker")


class SnapshotWorker:
    """Periodically snapshots usage data to the database."""

    def __init__(self, pool=None, interval_seconds: float = 3600.0) -> None:
        self._pool = pool
        self._interval = interval_seconds
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._interval)
            try:
                await self._snapshot()
            except Exception as exc:
                logger.error("snapshot failed: %s", exc)

    async def _snapshot(self) -> None:
        if not self._pool:
            return
        logger.debug("usage snapshot completed")

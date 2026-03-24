"""Background DB flush for PendingHistory.

Mirrors Go internal/channels/history_flush.go (simplified).
"""
from __future__ import annotations

import asyncio
import logging
from collections import deque
from typing import Any, Optional

logger = logging.getLogger("pyclaw.channels.history_flush")

FLUSH_BATCH_MAX = 20
FLUSH_INTERVAL = 2.0  # seconds


class HistoryFlusher:
    """Buffers pending messages and flushes to DB in batches.

    Args:
        pool:         asyncpg Pool (or any object with an ``executemany`` method).
        channel_name: Identifier for the owning channel (used in log lines).
    """

    def __init__(self, pool: Any, channel_name: str) -> None:
        self._pool = pool
        self._channel_name = channel_name
        self._queue: deque[dict] = deque()
        self._task: Optional[asyncio.Task] = None
        self._running = False

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def enqueue(self, msg: dict) -> None:
        """Add a message dict to the pending-flush buffer."""
        self._queue.append(msg)

    async def start(self) -> None:
        """Start the background flush loop."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._flush_loop(), name=f"history_flush:{self._channel_name}")
        logger.debug("history_flush.started", extra={"channel": self._channel_name})

    async def stop(self) -> None:
        """Stop the background flush loop and drain remaining messages."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        # Final drain
        if self._queue:
            await self.flush_now()
        logger.debug("history_flush.stopped", extra={"channel": self._channel_name})

    async def flush_now(self) -> int:
        """Force flush the entire buffer to DB. Returns count of messages flushed."""
        if not self._queue:
            return 0

        batch: list[dict] = []
        while self._queue and len(batch) < FLUSH_BATCH_MAX:
            batch.append(self._queue.popleft())

        if not batch:
            return 0

        try:
            await self._write_batch(batch)
            logger.debug(
                "history_flush.flushed",
                extra={"channel": self._channel_name, "count": len(batch)},
            )
            return len(batch)
        except Exception as exc:
            logger.error(
                "history_flush.write_failed",
                extra={"channel": self._channel_name, "error": str(exc)},
            )
            # Re-queue on failure (prepend so order is preserved)
            for msg in reversed(batch):
                self._queue.appendleft(msg)
            return 0

    # ── internals ─────────────────────────────────────────────────────────────

    async def _flush_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(FLUSH_INTERVAL)
                if self._queue:
                    await self.flush_now()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(
                    "history_flush.loop_error",
                    extra={"channel": self._channel_name, "error": str(exc)},
                )

    async def _write_batch(self, batch: list[dict]) -> None:
        """Persist a batch of messages to the database.

        Expects messages to have at minimum: session_key, role, content.
        """
        if not batch:
            return
        # Build rows for executemany
        rows = [
            (
                msg.get("session_key", ""),
                msg.get("role", ""),
                msg.get("content", ""),
                msg.get("channel", self._channel_name),
                msg.get("metadata"),
            )
            for msg in batch
        ]
        await self._pool.executemany(
            """
            INSERT INTO channel_history
                (session_key, role, content, channel, metadata)
            VALUES ($1, $2, $3, $4, $5::jsonb)
            ON CONFLICT DO NOTHING
            """,
            rows,
        )

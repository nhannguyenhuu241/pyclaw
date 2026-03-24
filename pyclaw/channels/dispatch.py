"""Outbound message dispatch — routes messages to the correct channel.

Mirrors Go internal/channels/dispatch.go.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.dispatch")

# Internal channels skipped in outbound dispatch
_SKIP_CHANNELS: frozenset[str] = frozenset({"cli", "system", "subagent", "browser", "ws"})


class OutboundDispatcher:
    """Routes outbound messages from bus to registered channels.

    Skips internal channels. Handles missing channels with a warning.
    """

    def __init__(self, channel_manager) -> None:
        self._manager = channel_manager
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def dispatch(self, msg) -> None:
        """Send outbound message to the target channel.

        Skips internal channels. Warns and returns if channel not found.
        Logs errors on send failure without raising.
        """
        channel_name = getattr(msg, "channel", "") or ""
        if channel_name in _SKIP_CHANNELS:
            logger.debug("dispatch.skip_internal", channel=channel_name)
            return

        ch = self._manager.get(channel_name)
        if ch is None:
            logger.warning("dispatch.channel_not_found", channel=channel_name)
            return

        try:
            await ch.send(msg)
        except Exception as exc:
            logger.error("dispatch.send_failed", channel=channel_name, error=str(exc))

    async def start(self) -> None:
        """Mark dispatcher as running (bus integration hook)."""
        self._running = True
        logger.info("dispatch.started")

    async def stop(self) -> None:
        """Stop the dispatcher."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("dispatch.stopped")

"""Channel Manager — register, start, stop, route outbound messages.

Mirrors Go's internal/channels/manager.go.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Optional

from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.manager")


class ChannelManager:
    """Manages all registered channels and dispatches outbound messages."""

    def __init__(self) -> None:
        self._channels: dict[str, Channel] = {}
        self._inbound_handler: Optional[Callable] = None

    def register(self, channel: Channel) -> None:
        self._channels[channel.name] = channel
        if self._inbound_handler:
            channel.set_inbound_handler(self._inbound_handler)
        logger.info("channel.registered", channel=channel.name, type=channel.channel_type)

    def set_inbound_handler(self, handler: Callable) -> None:
        """Set the global async handler for all inbound messages."""
        self._inbound_handler = handler
        for ch in self._channels.values():
            ch.set_inbound_handler(handler)

    async def start_all(self) -> None:
        if not self._channels:
            logger.warning("channel.no_channels_registered")
            return
        for name, ch in self._channels.items():
            try:
                await ch.start()
                logger.info("channel.started", channel=name)
            except Exception as exc:
                logger.error("channel.start_failed", channel=name, error=str(exc))

    async def stop_all(self) -> None:
        for name, ch in self._channels.items():
            try:
                await ch.stop()
                logger.info("channel.stopped", channel=name)
            except Exception as exc:
                logger.error("channel.stop_failed", channel=name, error=str(exc))

    async def send(self, msg: OutboundMessage) -> None:
        """Route outbound message to the correct channel."""
        ch = self._channels.get(msg.channel)
        if not ch:
            logger.warning("channel.not_found", channel=msg.channel)
            return
        try:
            await ch.send(msg)
        except Exception as exc:
            logger.error("channel.send_failed", channel=msg.channel, error=str(exc))

    def get(self, name: str) -> Optional[Channel]:
        return self._channels.get(name)

    def status(self) -> dict[str, Any]:
        return {
            name: {"type": ch.channel_type, "running": ch.is_running()}
            for name, ch in self._channels.items()
        }


# ── Global singleton ──────────────────────────────────────────────────────────

_manager: Optional[ChannelManager] = None


def get_channel_manager() -> Optional[ChannelManager]:
    return _manager


def init_channel_manager() -> ChannelManager:
    global _manager
    _manager = ChannelManager()
    return _manager

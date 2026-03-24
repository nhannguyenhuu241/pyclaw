"""Channel Protocol — ABC for all messaging platform integrations.

Mirrors Go's internal/channels/channel.go interface.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class InboundMessage:
    """Normalized inbound message from any channel."""
    channel: str            # channel name (e.g. "telegram", "discord")
    chat_id: str            # platform chat/channel/room ID
    user_id: str            # platform user ID
    username: str           # display name (may be empty)
    text: str               # message text
    message_id: str = ""    # platform message ID
    thread_id: str = ""     # thread/reply-to ID (if any)
    attachments: list[dict] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class OutboundMessage:
    """Message to send to a channel."""
    channel: str
    chat_id: str
    text: str
    thread_id: str = ""
    reply_to: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class Channel(ABC):
    """Base channel interface. All channels must implement this."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique channel instance name (e.g. 'telegram', 'discord-main')."""

    @property
    @abstractmethod
    def channel_type(self) -> str:
        """Platform type (e.g. 'telegram', 'discord', 'slack')."""

    @abstractmethod
    async def start(self) -> None:
        """Start receiving messages (polling or webhook listener)."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the channel gracefully."""

    @abstractmethod
    def is_running(self) -> bool:
        """Return True if channel is actively listening."""

    @abstractmethod
    async def send(self, msg: OutboundMessage) -> None:
        """Send an outbound message to the platform."""

    def set_inbound_handler(self, handler) -> None:
        """Register callback for inbound messages: async (InboundMessage) -> None."""
        self._inbound_handler = handler

    async def _handle_inbound(self, msg: InboundMessage) -> None:
        h = getattr(self, "_inbound_handler", None)
        if h:
            await h(msg)

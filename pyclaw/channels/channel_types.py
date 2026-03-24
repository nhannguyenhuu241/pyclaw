"""Channel type constants, policies, and MsgContext.

Mirrors Go internal/channels/channel.go.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

# Internal channels excluded from outbound dispatch
INTERNAL_CHANNELS: frozenset[str] = frozenset({"cli", "system", "subagent", "browser", "ws"})


def is_internal_channel(name: str) -> bool:
    """Return True if the channel name is an internal (non-outbound) channel."""
    return name in INTERNAL_CHANNELS


class DMPolicy(str, Enum):
    """Direct-message access policy for a channel instance."""
    PAIRING = "pairing"
    ALLOWLIST = "allowlist"
    OPEN = "open"
    DISABLED = "disabled"


class GroupPolicy(str, Enum):
    """Group/room access policy for a channel instance."""
    OPEN = "open"
    ALLOWLIST = "allowlist"
    DISABLED = "disabled"


# Channel type name constants
TYPE_TELEGRAM = "telegram"
TYPE_DISCORD = "discord"
TYPE_SLACK = "slack"
TYPE_FEISHU = "feishu"
TYPE_WHATSAPP = "whatsapp"
TYPE_ZALO_OA = "zalo_oa"
TYPE_ZALO_PERSONAL = "zalo_personal"


@dataclass
class MsgContext:
    """Context attached to inbound/outbound channel messages."""
    channel: str = ""
    chat_id: str = ""
    user_id: str = ""
    username: str = ""
    message_id: str = ""
    is_group: bool = False
    reply_to: str = ""
    thread_id: str = ""
    platform_data: dict = field(default_factory=dict)

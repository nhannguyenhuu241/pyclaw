"""Bus message and event types — mirrors Go internal/bus/types.go."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from uuid import UUID


@dataclass
class MediaFile:
    path: str = ""
    mime_type: str = ""


@dataclass
class MediaAttachment:
    url: str = ""
    content_type: str = ""
    caption: str = ""


@dataclass
class InboundMessage:
    channel: str = ""
    sender_id: str = ""
    chat_id: str = ""
    content: str = ""
    media: list[MediaFile] = field(default_factory=list)
    session_key: str = ""
    peer_kind: str = ""  # "direct" | "group"
    tenant_id: Optional[UUID] = None
    agent_id: str = ""
    user_id: str = ""
    history_limit: int = 0
    tool_allow: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class OutboundMessage:
    channel: str = ""
    chat_id: str = ""
    content: str = ""
    media: list[MediaAttachment] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class Event:
    name: str = ""
    payload: Any = None
    tenant_id: Optional[UUID] = None


# Cache invalidation kind constants
CACHE_KIND_AGENT = "agent"
CACHE_KIND_BOOTSTRAP = "bootstrap"
CACHE_KIND_SKILL = "skill"
CACHE_KIND_TENANT = "tenant"
CACHE_KIND_PROVIDER = "provider"
CACHE_KIND_CHANNEL = "channel"
CACHE_KIND_MCP = "mcp"

MessageHandler = Callable[[InboundMessage], Any]
EventHandler = Callable[[Event], Any]

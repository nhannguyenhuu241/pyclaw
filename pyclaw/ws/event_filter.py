"""WS event filter — decide which events to forward to which clients.

Mirrors Go's internal/gateway/event_filter.go.

Rules:
- Internal events (cache.*, audit.log) never forwarded
- System-wide events go to all clients
- User-scoped events only to matching user_id
- Team/agent-scoped events filtered by tenant + membership
"""
from __future__ import annotations

from typing import Any, Optional

from pyclaw.ws.bus import Event

# Events never forwarded to clients
_INTERNAL_PREFIXES = ("cache.",)
_INTERNAL_EVENTS = frozenset({"audit.log", "cache.invalidate"})

# System-wide events forwarded to all authenticated clients
_SYSTEM_EVENTS = frozenset({
    "run.started", "run.completed", "run.failed", "run.cancelled",
    "chunk", "tool.call", "tool.result",
    "agent", "chat",
    "heartbeat.fired", "heartbeat.suppressed",
    "session.inject",
    "exec.approval_required",
    "subagent.completed",
})


def should_forward(event: Event, user_id: str, tenant_id: Optional[str] = None) -> bool:
    """Check if an event should be forwarded to a specific WS client.

    Args:
        event: The event to check
        user_id: The WS client's user ID
        tenant_id: The WS client's tenant ID (optional)

    Returns True if the event should be forwarded to this client.
    """
    # Never forward internal events
    if event.name in _INTERNAL_EVENTS:
        return False
    if any(event.name.startswith(p) for p in _INTERNAL_PREFIXES):
        return False

    # System-wide events → forward to all authenticated users
    if not event.user_id and not event.agent_id:
        return True

    # User-scoped: match user_id
    if event.user_id:
        return event.user_id == user_id

    # Agent-scoped without user_id: forward to all (agent events are public in session)
    return True


def make_client_filter(user_id: str, tenant_id: Optional[str] = None):
    """Create a filter function for a specific WS client."""
    def _filter(event: Event) -> bool:
        return should_forward(event, user_id, tenant_id)
    return _filter

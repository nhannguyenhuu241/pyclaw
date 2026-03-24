"""Scheduler error constants.

Mirrors Go's internal/scheduler/errors.go.
"""
from __future__ import annotations

# ── Sentinel errors ───────────────────────────────────────────────────────────

class ErrQueueFull(Exception):
    """Raised when a session queue is full (drop=new policy)."""


class ErrQueueDropped(Exception):
    """Raised when a queued message is evicted to make room (drop=old policy)."""


class ErrMessageStale(Exception):
    """Raised when a queued message is stale (enqueued before an abort)."""


class ErrGatewayDraining(Exception):
    """Raised when the gateway is shutting down and new requests cannot be accepted."""


class ErrLaneCleared(Exception):
    """Raised when a session queue is reset during restart."""

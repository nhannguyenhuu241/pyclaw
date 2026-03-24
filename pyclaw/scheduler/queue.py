"""Session queue — per-session message queuing with queue modes.

Mirrors Go's internal/scheduler/queue.go.
Provides configurable queuing behavior when an agent session is busy.
"""
from __future__ import annotations

from enum import Enum
from typing import Any


class QueueMode(str, Enum):
    """How to handle incoming messages when session is busy."""
    QUEUE = "queue"          # FIFO: wait until current finishes
    FOLLOWUP = "followup"    # Queue as follow-up after current run
    INTERRUPT = "interrupt"  # Cancel current run, start new message
    DROP = "drop"            # Drop new message if session is busy


class DropPolicy(str, Enum):
    """Which messages to drop when the queue is full."""
    DROP_NEW = "new"   # Drop the incoming message (default)
    DROP_OLD = "old"   # Evict the oldest queued message


class QueueConfig:
    """Configuration for session queue behavior."""

    def __init__(
        self,
        mode: QueueMode = QueueMode.QUEUE,
        drop_policy: DropPolicy = DropPolicy.DROP_NEW,
        max_queued: int = 10,
        max_concurrent: int = 1,
    ) -> None:
        self.mode = mode
        self.drop_policy = drop_policy
        self.max_queued = max_queued
        self.max_concurrent = max_concurrent


# Default queue config (mirrors Go defaults)
DEFAULT_QUEUE_CONFIG = QueueConfig(
    mode=QueueMode.QUEUE,
    drop_policy=DropPolicy.DROP_NEW,
    max_queued=10,
    max_concurrent=1,
)

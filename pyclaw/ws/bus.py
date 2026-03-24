"""Event bus — asyncio pub/sub for real-time WS event broadcasting.

Each subscriber gets an asyncio.Queue. Publisher puts events into all queues.
Mirrors Go's internal/bus/bus.go pattern.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class Event:
    name: str
    payload: Any = None
    user_id: str = ""   # scope to specific user (empty = broadcast all)
    agent_id: str = ""  # scope to specific agent


class EventBus:
    def __init__(self, queue_size: int = 256) -> None:
        self._queue_size = queue_size
        self._subscribers: dict[str, asyncio.Queue] = {}  # subscriber_id → queue
        self._filters: dict[str, Callable[[Event], bool]] = {}  # subscriber_id → filter fn
        self._lock = asyncio.Lock()

    async def subscribe(
        self,
        subscriber_id: str,
        filter_fn: Optional[Callable[[Event], bool]] = None,
    ) -> asyncio.Queue:
        """Register a subscriber. Returns the queue to drain for events."""
        async with self._lock:
            q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_size)
            self._subscribers[subscriber_id] = q
            if filter_fn:
                self._filters[subscriber_id] = filter_fn
        return q

    async def unsubscribe(self, subscriber_id: str) -> None:
        async with self._lock:
            self._subscribers.pop(subscriber_id, None)
            self._filters.pop(subscriber_id, None)

    def publish(self, event: Event) -> None:
        """Publish event to all matching subscribers (non-blocking, drops if queue full)."""
        for sub_id, q in list(self._subscribers.items()):
            fn = self._filters.get(sub_id)
            if fn and not fn(event):
                continue
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # slow consumer — drop event rather than block

    async def publish_async(self, event: Event) -> None:
        """Async publish (waits up to 0.1s per subscriber)."""
        for sub_id, q in list(self._subscribers.items()):
            fn = self._filters.get(sub_id)
            if fn and not fn(event):
                continue
            try:
                await asyncio.wait_for(q.put(event), timeout=0.1)
            except (asyncio.TimeoutError, asyncio.QueueFull):
                pass


# Global bus singleton (initialized at app startup)
_bus: Optional[EventBus] = None


def get_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus


def init_bus() -> EventBus:
    global _bus
    _bus = EventBus()
    return _bus

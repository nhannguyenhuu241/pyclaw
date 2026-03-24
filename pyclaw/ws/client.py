"""WebSocket client connection state.

Mirrors Go's internal/gateway/client.go.
Each connected client is represented by a WSClient dataclass.
ConnectionManager tracks all active connections.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import WebSocket

from pyclaw.ws.protocol import EventFrame, ResponseFrame


@dataclass
class WSClient:
    """Represents one active WebSocket connection."""
    id: str
    websocket: WebSocket
    authenticated: bool = False
    user_id: str = ""
    locale: str = "en"
    remote_addr: str = ""
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Per-client event queue (drained by write pump)
    _event_queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=512))

    # Active run tasks: session_key → asyncio.Task
    _active_runs: dict[str, asyncio.Task] = field(default_factory=dict)

    # Sequence counter for event ordering
    _seq: int = 0

    def next_seq(self) -> int:
        self._seq += 1
        return self._seq

    async def send_response(self, resp: ResponseFrame) -> None:
        """Send a response frame directly to the WebSocket."""
        try:
            await self.websocket.send_text(resp.to_json())
        except Exception:
            pass

    def enqueue_event(self, event: EventFrame) -> None:
        """Queue an event to be sent by the write pump."""
        try:
            self._event_queue.put_nowait(event)
        except asyncio.QueueFull:
            pass  # slow consumer — drop

    def track_run(self, session_key: str, task: asyncio.Task) -> None:
        self._active_runs[session_key] = task

    def cancel_run(self, session_key: str) -> bool:
        task = self._active_runs.get(session_key)
        if task and not task.done():
            task.cancel()
            return True
        return False

    def cleanup_run(self, session_key: str) -> None:
        self._active_runs.pop(session_key, None)

    def is_session_busy(self, session_key: str) -> bool:
        task = self._active_runs.get(session_key)
        return task is not None and not task.done()


class ConnectionManager:
    """Manages all active WebSocket connections."""

    def __init__(self) -> None:
        self._clients: dict[str, WSClient] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, remote_addr: str = "") -> WSClient:
        await websocket.accept()
        client = WSClient(
            id=str(uuid.uuid4()),
            websocket=websocket,
            remote_addr=remote_addr,
        )
        async with self._lock:
            self._clients[client.id] = client
        return client

    async def disconnect(self, client_id: str) -> None:
        async with self._lock:
            self._clients.pop(client_id, None)

    def get(self, client_id: str) -> Optional[WSClient]:
        return self._clients.get(client_id)

    def count(self) -> int:
        return len(self._clients)

    def broadcast_event(self, event: EventFrame, user_id: str = "") -> None:
        """Broadcast an event to all clients (optionally filtered by user_id)."""
        for client in list(self._clients.values()):
            if user_id and client.user_id != user_id:
                continue
            client.enqueue_event(event)


# Global connection manager singleton
_manager: Optional[ConnectionManager] = None


def get_manager() -> ConnectionManager:
    global _manager
    if _manager is None:
        _manager = ConnectionManager()
    return _manager


def init_manager() -> ConnectionManager:
    global _manager
    _manager = ConnectionManager()
    return _manager

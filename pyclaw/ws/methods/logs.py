"""logs.* WS RPC methods — log streaming.

Mirrors Go's internal/gateway/methods/logs.go.
Streams recent log lines to the client.
"""
from __future__ import annotations

import asyncio
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response, make_event,
)

# In-memory ring buffer for recent log lines
_LOG_BUFFER: list[str] = []
_LOG_BUFFER_MAX = 500
_LOG_LOCK = asyncio.Lock()


def append_log(line: str) -> None:
    """Append a log line to the ring buffer (called by logging handler)."""
    _LOG_BUFFER.append(line)
    if len(_LOG_BUFFER) > _LOG_BUFFER_MAX:
        del _LOG_BUFFER[0]


def make_logs_methods(pool=None):

    async def handle_start(client: WSClient, frame: RequestFrame) -> None:
        """Start streaming logs — send recent buffer then live updates."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        lines = int((params.get("lines") or 50) if isinstance(params, dict) else 50)
        level = str((params.get("level") or "info") if isinstance(params, dict) else "info")

        # Send recent buffer
        recent = list(_LOG_BUFFER[-lines:])
        await client.send_response(ok_response(frame.id, {
            "started": True,
            "buffered_lines": len(recent),
        }))
        for line in recent:
            client.enqueue_event(make_event("log", {"line": line, "buffered": True}, seq=client.next_seq()))

    async def handle_stop(client: WSClient, frame: RequestFrame) -> None:
        """Stop log streaming."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        await client.send_response(ok_response(frame.id, {"stopped": True}))

    return {
        "logs.start": handle_start,
        "logs.stop":  handle_stop,
    }

"""Announce queue tool — broadcast results with debounce.

Mirrors Go's internal/tools/announce_queue.go.
Batches subagent results and delivers after a debounce window.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Optional

from pyclaw.tools.registry import ToolResult


class AnnounceQueue:
    """Debounced message queue for batching subagent results per session."""

    def __init__(self, debounce_seconds: float = 1.0, on_drain: Optional[Callable] = None) -> None:
        self._debounce = debounce_seconds
        self._on_drain = on_drain
        self._queues: dict[str, list] = {}
        self._timers: dict[str, asyncio.TimerHandle] = {}

    def add(self, session_key: str, item: Any, metadata: Optional[dict] = None) -> None:
        """Add item to the queue for a session. Resets debounce timer."""
        if session_key not in self._queues:
            self._queues[session_key] = []
        self._queues[session_key].append({"item": item, "metadata": metadata or {}})

        # Reset debounce timer (only within a running async loop)
        if session_key in self._timers:
            self._timers[session_key].cancel()
        try:
            loop = asyncio.get_running_loop()
            self._timers[session_key] = loop.call_later(
                self._debounce, self._drain, session_key
            )
        except RuntimeError:
            pass  # Not in async context — caller must flush() manually

    def _drain(self, session_key: str) -> None:
        items = self._queues.pop(session_key, [])
        self._timers.pop(session_key, None)
        if items and self._on_drain:
            asyncio.ensure_future(self._on_drain(session_key, items))

    def flush(self, session_key: str) -> list:
        """Immediate drain without waiting for debounce."""
        if session_key in self._timers:
            self._timers[session_key].cancel()
            del self._timers[session_key]
        return self._queues.pop(session_key, [])


class AnnounceTool:
    """Broadcast a message to all channel subscribers of a session."""

    def __init__(self, channel_manager=None) -> None:
        self._channel_mgr = channel_manager

    def tool_name(self) -> str:
        return "announce"

    def tool_description(self) -> str:
        return "Broadcast a message to all channel subscribers of the current session."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["message"],
            "properties": {
                "message": {"type": "string", "description": "Message to broadcast"},
                "channel": {"type": "string", "description": "Specific channel to send to (optional)"},
                "chat_id": {"type": "string", "description": "Specific chat ID (optional)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        message = str(arguments.get("message") or "")
        channel = str(arguments.get("channel") or "")
        chat_id = str(arguments.get("chat_id") or "")
        if not message:
            return ToolResult.error("message is required")

        mgr = self._channel_mgr
        if mgr is None:
            try:
                from pyclaw.channels.manager import get_channel_manager
                mgr = get_channel_manager()
            except Exception:
                pass

        if not mgr:
            return ToolResult.error("channel manager not available")

        if channel and chat_id:
            from pyclaw.channels.protocol import OutboundMessage
            await mgr.send(OutboundMessage(channel=channel, chat_id=chat_id, text=message))
            return ToolResult.ok(f"Message sent to {channel}:{chat_id}")

        # Broadcast to all channels
        status = mgr.status()
        sent = 0
        for ch_name in status:
            if context.get("chat_id") and context.get("channel") == ch_name:
                from pyclaw.channels.protocol import OutboundMessage
                await mgr.send(OutboundMessage(
                    channel=ch_name,
                    chat_id=str(context.get("chat_id", "")),
                    text=message,
                ))
                sent += 1
        return ToolResult.ok(f"Announcement sent to {sent} channel(s)" if sent else "[No active channel context to announce to]")

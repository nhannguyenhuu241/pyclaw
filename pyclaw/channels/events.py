"""Channel event handler — routes agent events to streaming/reaction channels.

Mirrors Go internal/channels/ event dispatch (simplified).
"""
from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger("pyclaw.channels.events")

# Agent event types (mirrors Go protocol constants)
EVENT_RUN_STARTED = "run.started"
EVENT_CHUNK = "chunk"
EVENT_TOOL_CALL = "tool.call"
EVENT_TOOL_RESULT = "tool.result"
EVENT_RUN_COMPLETED = "run.completed"
EVENT_RUN_FAILED = "run.failed"
EVENT_THINKING = "thinking"
EVENT_STATUS = "status"

_ALL_EVENTS = {
    EVENT_RUN_STARTED,
    EVENT_CHUNK,
    EVENT_TOOL_CALL,
    EVENT_TOOL_RESULT,
    EVENT_RUN_COMPLETED,
    EVENT_RUN_FAILED,
    EVENT_THINKING,
    EVENT_STATUS,
}


class ChannelEventHandler:
    """Routes agent lifecycle events to the appropriate channel for streaming/reactions.

    The channel_manager is expected to be a ChannelManager instance (or any object
    with a ``send(channel_name, message)`` / ``send_to_run(run_id, event)`` method).
    """

    def __init__(self, channel_manager: Any) -> None:
        self._manager = channel_manager
        # run_id → channel_name mapping (populated externally when a run is dispatched)
        self._run_channels: dict[str, str] = {}

    # ── registration ──────────────────────────────────────────────────────────

    def register_run(self, run_id: str, channel_name: str) -> None:
        """Associate a run_id with the channel it originated from."""
        self._run_channels[run_id] = channel_name

    def unregister_run(self, run_id: str) -> None:
        """Remove run→channel mapping when run is done."""
        self._run_channels.pop(run_id, None)

    # ── routing ───────────────────────────────────────────────────────────────

    async def handle_event(
        self,
        event_type: str,
        run_id: str,
        payload: Any,
    ) -> None:
        """Route a typed agent event to the originating channel."""
        if event_type == EVENT_CHUNK:
            text = payload if isinstance(payload, str) else (payload or {}).get("text", "")
            await self.handle_chunk(run_id, text)
        elif event_type == EVENT_RUN_COMPLETED:
            await self.handle_run_completed(run_id, payload)
        elif event_type == EVENT_RUN_FAILED:
            error = payload if isinstance(payload, str) else str(payload)
            await self.handle_run_failed(run_id, error)
        else:
            # Generic forward — channel decides how to handle it
            channel_name = self._run_channels.get(run_id)
            if channel_name:
                ch = self._get_channel(channel_name)
                if ch and hasattr(ch, "on_agent_event"):
                    try:
                        await ch.on_agent_event(event_type, run_id, payload)
                    except Exception as exc:
                        logger.warning(
                            "channel_events.forward_failed",
                            event_type=event_type,
                            run_id=run_id,
                            error=str(exc),
                        )

    async def handle_chunk(self, run_id: str, text: str) -> None:
        """Forward a streaming text chunk to the originating channel."""
        if not text:
            return
        channel_name = self._run_channels.get(run_id)
        if not channel_name:
            return
        ch = self._get_channel(channel_name)
        if ch and hasattr(ch, "stream_chunk"):
            try:
                await ch.stream_chunk(run_id, text)
            except Exception as exc:
                logger.warning(
                    "channel_events.chunk_failed",
                    run_id=run_id,
                    channel=channel_name,
                    error=str(exc),
                )

    async def handle_run_completed(self, run_id: str, result: Any) -> None:
        """Notify the channel that a run finished successfully."""
        channel_name = self._run_channels.get(run_id)
        if not channel_name:
            return
        ch = self._get_channel(channel_name)
        if ch and hasattr(ch, "on_run_completed"):
            try:
                await ch.on_run_completed(run_id, result)
            except Exception as exc:
                logger.warning(
                    "channel_events.completed_failed",
                    run_id=run_id,
                    channel=channel_name,
                    error=str(exc),
                )
        self.unregister_run(run_id)

    async def handle_run_failed(self, run_id: str, error: str) -> None:
        """Notify the channel that a run failed."""
        channel_name = self._run_channels.get(run_id)
        if not channel_name:
            return
        ch = self._get_channel(channel_name)
        if ch and hasattr(ch, "on_run_failed"):
            try:
                await ch.on_run_failed(run_id, error)
            except Exception as exc:
                logger.warning(
                    "channel_events.failed_notify_error",
                    run_id=run_id,
                    channel=channel_name,
                    error=str(exc),
                )
        self.unregister_run(run_id)

    # ── helpers ───────────────────────────────────────────────────────────────

    def _get_channel(self, name: str) -> Optional[Any]:
        """Retrieve a channel by name from the manager."""
        try:
            channels = getattr(self._manager, "_channels", {})
            return channels.get(name)
        except Exception:
            return None

"""Channel history management — pending messages ring buffer.

Mirrors key parts of Go internal/channels/history.go.
Used for group chat context: accumulates messages between agent responses.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.history")


@dataclass
class HistoryMessage:
    sender: str
    sender_id: str
    body: str
    message_id: str = ""
    timestamp: float = field(default_factory=time.time)


class PendingHistory:
    """Per-channel pending message history with optional DB persistence.

    Used for group chat context: accumulates messages between agent responses.
    Ring buffer capped at `limit` messages per history_key.
    """

    def __init__(
        self,
        channel_name: str,
        pool=None,
        limit: int = 50,
    ) -> None:
        self._channel_name = channel_name
        self._pool = pool
        self._limit = limit
        # history_key → deque of HistoryMessage
        self._buffers: dict[str, deque[HistoryMessage]] = {}

    def _buf(self, history_key: str) -> deque[HistoryMessage]:
        if history_key not in self._buffers:
            self._buffers[history_key] = deque(maxlen=self._limit)
        return self._buffers[history_key]

    def record(self, history_key: str, msg: HistoryMessage) -> int:
        """Append a message to the buffer. Returns current count."""
        if not msg.timestamp:
            msg.timestamp = time.time()
        buf = self._buf(history_key)
        buf.append(msg)
        return len(buf)

    def get(self, history_key: str) -> list[HistoryMessage]:
        """Return all messages in the buffer (oldest first)."""
        return list(self._buf(history_key))

    def clear(self, history_key: str) -> None:
        """Clear the buffer for a history key."""
        if history_key in self._buffers:
            self._buffers[history_key].clear()

    async def load_from_db(self, history_key: str) -> list[HistoryMessage]:
        """Load persisted messages from the database into the buffer.

        Table: channel_pending_history (channel_name, history_key, sender,
        sender_id, body, message_id, created_at).
        """
        if self._pool is None:
            return []

        sql = """
            SELECT sender, sender_id, body, message_id,
                   EXTRACT(EPOCH FROM created_at)::float AS ts
            FROM channel_pending_history
            WHERE channel_name = $1 AND history_key = $2
            ORDER BY created_at ASC
            LIMIT $3
        """
        try:
            rows = await self._pool.fetch(sql, self._channel_name, history_key, self._limit)
        except Exception as exc:
            logger.warning("history.load_error", key=history_key, error=str(exc))
            return []

        buf = self._buf(history_key)
        buf.clear()
        for row in rows:
            msg = HistoryMessage(
                sender=row["sender"],
                sender_id=row["sender_id"],
                body=row["body"],
                message_id=row["message_id"] or "",
                timestamp=float(row["ts"] or 0.0),
            )
            buf.append(msg)
        return list(buf)

    def format_for_context(self, history_key: str) -> str:
        """Return formatted string like 'Alice: hello\\nBob: world\\n'."""
        lines = []
        for msg in self._buf(history_key):
            lines.append(f"{msg.sender}: {msg.body}")
        return "\n".join(lines) + ("\n" if lines else "")

    def count(self, history_key: str) -> int:
        """Return current message count for the history key."""
        return len(self._buf(history_key))

"""Telegram streaming — progressive message editing as LLM generates output.

Mirrors Go's internal/channels/telegram/stream.go.

Approach:
1. Send initial message with first chunk
2. Edit the message periodically as more content arrives (debounced)
3. Final edit with complete content
"""
from __future__ import annotations

import asyncio
from typing import Optional, TYPE_CHECKING

from pyclaw.channels.format import TELEGRAM_MAX, md_to_telegram
from pyclaw.logging_config import get_logger

if TYPE_CHECKING:
    from pyclaw.channels.telegram import TelegramChannel

logger = get_logger("pyclaw.channels.telegram_stream")

_EDIT_DEBOUNCE = 1.5  # seconds between edits (Telegram rate limit: ~20 edits/min)
_MIN_CHARS_TO_EDIT = 20  # don't edit for tiny increments


class TelegramStream:
    """Manages streaming LLM output to a Telegram message via progressive edits."""

    def __init__(self, channel: "TelegramChannel", chat_id: str, thread_id: str = "") -> None:
        self._channel = channel
        self._chat_id = chat_id
        self._thread_id = thread_id
        self._message_id: Optional[str] = None
        self._buffer = ""
        self._last_edit = 0.0
        self._edit_task: Optional[asyncio.Task] = None
        self._stopped = False

    async def start(self, initial_text: str = "▌") -> Optional[str]:
        """Send initial message and return message_id."""
        from pyclaw.channels.protocol import OutboundMessage
        if self._channel._client and self._channel._running:
            payload = {
                "chat_id": self._chat_id,
                "text": initial_text,
                "parse_mode": "HTML",
            }
            if self._thread_id:
                payload["message_thread_id"] = self._thread_id
            try:
                resp = await self._channel._client.post(
                    f"{self._channel._base}/sendMessage", json=payload, timeout=15.0,
                )
                data = resp.json()
                if data.get("ok"):
                    self._message_id = str(data["result"]["message_id"])
                    self._buffer = initial_text
                    return self._message_id
            except Exception as exc:
                logger.warning("telegram_stream.start_failed", error=str(exc))
        return None

    async def update(self, new_chunk: str) -> None:
        """Add new chunk to buffer and schedule edit."""
        self._buffer += new_chunk
        if not self._message_id or self._stopped:
            return
        import time
        now = time.monotonic()
        # Debounce: don't edit too frequently
        if (now - self._last_edit) < _EDIT_DEBOUNCE:
            # Schedule a deferred edit if not already pending
            if not self._edit_task or self._edit_task.done():
                self._edit_task = asyncio.create_task(self._deferred_edit())
        else:
            await self._do_edit()

    async def _deferred_edit(self) -> None:
        await asyncio.sleep(_EDIT_DEBOUNCE)
        if not self._stopped:
            await self._do_edit()

    async def _do_edit(self) -> None:
        if not self._message_id or not self._channel._client:
            return
        import time
        text = md_to_telegram(self._buffer)
        if len(text) > TELEGRAM_MAX:
            text = text[:TELEGRAM_MAX - 3] + "..."
        try:
            await self._channel._client.post(
                f"{self._channel._base}/editMessageText",
                json={
                    "chat_id": self._chat_id,
                    "message_id": int(self._message_id),
                    "text": text,
                    "parse_mode": "HTML",
                },
                timeout=10.0,
            )
            self._last_edit = time.monotonic()
        except Exception as exc:
            logger.debug("telegram_stream.edit_failed", error=str(exc))

    async def finish(self) -> None:
        """Send final edit with complete content."""
        self._stopped = True
        if self._edit_task and not self._edit_task.done():
            self._edit_task.cancel()
        await self._do_edit()  # Final edit

    @property
    def message_id(self) -> Optional[str]:
        return self._message_id

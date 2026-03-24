"""Typing indicator — send periodic typing action during agent processing.

Mirrors Go's internal/channels/typing/.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.typing")

_TYPING_INTERVAL = 4.0  # seconds between typing actions


class TypingIndicator:
    """Sends typing action periodically to keep the user informed."""

    def __init__(self, channel, chat_id: str) -> None:
        self._channel = channel
        self._chat_id = chat_id
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._loop(), name=f"typing-{self._chat_id}")

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while True:
            try:
                send_typing = getattr(self._channel, "send_typing", None)
                if send_typing:
                    await send_typing(self._chat_id)
            except Exception:
                pass
            await asyncio.sleep(_TYPING_INTERVAL)

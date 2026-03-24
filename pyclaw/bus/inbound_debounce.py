"""Inbound message debounce for rapid typing."""
from __future__ import annotations
import asyncio
from typing import Callable


class InboundDebounce:
    """Debounces rapid inbound messages (e.g. typing bursts)."""

    def __init__(self, delay: float = 0.5):
        self._delay = delay
        self._pending: dict[str, asyncio.Task] = {}

    async def debounce(self, key: str, handler: Callable, msg) -> None:
        if key in self._pending:
            self._pending[key].cancel()

        async def delayed():
            await asyncio.sleep(self._delay)
            await handler(msg)
            self._pending.pop(key, None)

        self._pending[key] = asyncio.create_task(delayed())

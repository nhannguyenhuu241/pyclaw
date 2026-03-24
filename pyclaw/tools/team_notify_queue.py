"""Team notification queue."""
from __future__ import annotations
from collections import deque
class TeamNotifyQueue:
    def __init__(self): self._queue: deque = deque(maxlen=100)
    def push(self, msg: dict) -> None: self._queue.append(msg)
    def pop_all(self) -> list[dict]: items = list(self._queue); self._queue.clear(); return items
__all__ = ["TeamNotifyQueue"]

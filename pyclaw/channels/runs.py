"""Channel run context tracking."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RunContext:
    """Context for a single agent run originating from a channel."""

    channel_name: str = ""
    chat_id: str = ""
    message_id: str = ""
    metadata: dict = field(default_factory=dict)
    streaming: bool = False
    block_reply_enabled: bool = False
    tool_status_enabled: bool = False
    stream: Optional[object] = None  # StreamHandle


class RunRegistry:
    """Thread-safe registry of active runs keyed by run_id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, RunContext] = {}

    def register(self, run_id: str, ctx: RunContext) -> None:
        with self._lock:
            self._runs[run_id] = ctx

    def get(self, run_id: str) -> Optional[RunContext]:
        with self._lock:
            return self._runs.get(run_id)

    def unregister(self, run_id: str) -> None:
        with self._lock:
            self._runs.pop(run_id, None)

    def is_streaming(self, run_id: str) -> bool:
        with self._lock:
            ctx = self._runs.get(run_id)
            return ctx.streaming if ctx else False

    def count(self) -> int:
        with self._lock:
            return len(self._runs)

"""Agent loop utilities — timing, tracing, tool timing.

Mirrors Go's internal/agent/loop_utils.go + tool_timing.go + loop_tracing.go.
"""
from __future__ import annotations

import time
from typing import Any

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.loop_utils")


class ToolTimer:
    """Tracks tool execution timing per run."""

    def __init__(self) -> None:
        self._timings: list[dict] = []
        self._start_times: dict[str, float] = {}

    def start(self, tool_name: str, call_id: str = "") -> None:
        key = f"{tool_name}:{call_id}"
        self._start_times[key] = time.monotonic()

    def stop(self, tool_name: str, call_id: str = "", is_error: bool = False) -> float:
        key = f"{tool_name}:{call_id}"
        start = self._start_times.pop(key, None)
        elapsed_ms = 0.0
        if start is not None:
            elapsed_ms = (time.monotonic() - start) * 1000
        self._timings.append({
            "tool": tool_name,
            "duration_ms": elapsed_ms,
            "error": is_error,
        })
        return elapsed_ms

    def total_ms(self) -> float:
        return sum(t["duration_ms"] for t in self._timings)

    def summary(self) -> list[dict]:
        return list(self._timings)


class RunTracer:
    """Lightweight tracer for agent loop runs."""

    def __init__(self, run_id: str, agent_id: str) -> None:
        self._run_id = run_id
        self._agent_id = agent_id
        self._start = time.monotonic()
        self._events: list[dict] = []

    def record(self, event: str, **kwargs: Any) -> None:
        self._events.append({
            "event": event,
            "elapsed_ms": (time.monotonic() - self._start) * 1000,
            **kwargs,
        })

    def finish(self) -> dict:
        elapsed = (time.monotonic() - self._start) * 1000
        return {
            "run_id": self._run_id,
            "agent_id": self._agent_id,
            "duration_ms": elapsed,
            "events": self._events,
        }


def truncate_tool_result(content: str, max_chars: int = 8000) -> str:
    """Truncate tool result to avoid context overflow."""
    if len(content) <= max_chars:
        return content
    half = max_chars // 2
    return content[:half] + f"\n\n[... {len(content) - max_chars} chars truncated ...]\n\n" + content[-half:]

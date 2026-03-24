"""Tool loop detection — prevents infinite tool call cycles.

Mirrors Go internal/agent/toolloop.go.
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.toolloop")

TOOL_LOOP_HISTORY_SIZE = 30
TOOL_LOOP_WARNING_THRESHOLD = 3
TOOL_LOOP_CRITICAL_THRESHOLD = 5
READ_ONLY_STREAK_WARNING = 8
READ_ONLY_STREAK_CRITICAL = 12

MUTATING_TOOLS: frozenset[str] = frozenset({
    "write_file",
    "edit",
    "spawn",
    "team_tasks",
    "message",
    "create_image",
    "create_video",
    "create_audio",
    "tts",
    "cron",
    "publish_skill",
    "sessions_send",
})


def _hash_call(tool_name: str, args: dict) -> str:
    """Return a stable SHA-256 hex digest for (tool_name, args_json)."""
    payload = json.dumps({"tool": tool_name, "args": args}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


class _CallRecord:
    __slots__ = ("tool_name", "args_hash", "result_hash")

    def __init__(self, tool_name: str, args_hash: str) -> None:
        self.tool_name = tool_name
        self.args_hash = args_hash
        self.result_hash: Optional[str] = None


class ToolLoopDetector:
    """Tracks recent tool calls and detects repetitive / read-only loops.

    Usage::

        detector = ToolLoopDetector()
        args_hash = detector.record("read_file", {"path": "/foo"})
        # ... call the tool ...
        detector.record_result(args_hash, result_text)
        level, msg = detector.detect("read_file", args_hash)
        if level == "critical":
            break  # abort agent loop
    """

    def __init__(self) -> None:
        # Ring buffer of recent calls
        self._history: deque[_CallRecord] = deque(maxlen=TOOL_LOOP_HISTORY_SIZE)
        # args_hash -> index into history for result recording
        self._pending: dict[str, _CallRecord] = {}
        # consecutive read-only tool calls
        self._read_only_streak: int = 0

    # ── Recording ─────────────────────────────────────────────────────────────

    def record(self, tool_name: str, args: dict) -> str:
        """Record a new tool call and return its args_hash."""
        args_hash = _hash_call(tool_name, args)
        rec = _CallRecord(tool_name, args_hash)
        self._history.append(rec)
        self._pending[args_hash] = rec
        return args_hash

    def record_result(self, args_hash: str, result: str) -> None:
        """Attach a result hash to a previously recorded call."""
        rec = self._pending.pop(args_hash, None)
        if rec is not None:
            rec.result_hash = hashlib.sha256(result.encode()).hexdigest()

    # ── Detection ─────────────────────────────────────────────────────────────

    def detect(self, tool_name: str, args_hash: str) -> tuple[str, str]:
        """Check if the current call is part of a repetition loop.

        Returns (level, message) where level is "", "warning", or "critical".
        """
        # Count how many times this exact (tool, args) pair appears in history
        repeat_count = sum(
            1 for r in self._history if r.args_hash == args_hash
        )

        if repeat_count >= TOOL_LOOP_CRITICAL_THRESHOLD:
            msg = (
                f"Tool loop detected: '{tool_name}' called with identical arguments "
                f"{repeat_count} times. Stopping to prevent infinite loop."
            )
            logger.warning("tool_loop.critical", extra={"tool": tool_name, "count": repeat_count})
            return ("critical", msg)

        if repeat_count >= TOOL_LOOP_WARNING_THRESHOLD:
            msg = (
                f"Possible tool loop: '{tool_name}' called with identical arguments "
                f"{repeat_count} times."
            )
            logger.warning("tool_loop.warning", extra={"tool": tool_name, "count": repeat_count})
            return ("warning", msg)

        return ("", "")

    # ── Read-only streak ──────────────────────────────────────────────────────

    def update_read_only_streak(self, tool_name: str) -> None:
        """Call after each tool invocation to track read-only streaks."""
        if tool_name in MUTATING_TOOLS:
            self._read_only_streak = 0
        else:
            self._read_only_streak += 1

    def check_read_only_streak(self) -> tuple[str, str]:
        """Return (level, message) if the read-only streak is concerning.

        Returns ("", "") when the streak is within normal bounds.
        """
        streak = self._read_only_streak

        if streak >= READ_ONLY_STREAK_CRITICAL:
            msg = (
                f"Agent has made {streak} consecutive read-only tool calls without "
                "any mutating action. Consider stopping or taking action."
            )
            logger.warning("tool_loop.read_only_critical", extra={"streak": streak})
            return ("critical", msg)

        if streak >= READ_ONLY_STREAK_WARNING:
            msg = (
                f"Agent has made {streak} consecutive read-only tool calls. "
                "Consider whether progress is being made."
            )
            logger.warning("tool_loop.read_only_warning", extra={"streak": streak})
            return ("warning", msg)

        return ("", "")

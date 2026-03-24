"""Tool rate limiter — per-tool per-agent rate limiting.

Mirrors Go's internal/tools/rate_limiter.go.
Prevents agents from spamming expensive tools (web_fetch, create_image, etc.)
"""
from __future__ import annotations

import asyncio
import time
from typing import Any


class ToolRateLimiter:
    """Token bucket rate limiter per (agent_id, tool_name) pair."""

    def __init__(self, max_per_minute: int = 60, max_per_hour: int = 300) -> None:
        self._per_minute = max_per_minute
        self._per_hour = max_per_hour
        # (agent_id, tool) → list of timestamps
        self._calls: dict[str, list[float]] = {}
        self._lock = asyncio.Lock()

    async def check(self, agent_id: str, tool_name: str) -> tuple[bool, str]:
        """Check if call is within rate limits. Returns (allowed, reason)."""
        key = f"{agent_id}:{tool_name}"
        now = time.time()

        async with self._lock:
            calls = self._calls.get(key, [])
            # Prune old calls
            minute_ago = now - 60
            hour_ago = now - 3600
            calls = [t for t in calls if t > hour_ago]

            minute_calls = sum(1 for t in calls if t > minute_ago)
            hour_calls = len(calls)

            if minute_calls >= self._per_minute:
                return False, f"Rate limit: max {self._per_minute} calls/minute for {tool_name}"
            if hour_calls >= self._per_hour:
                return False, f"Rate limit: max {self._per_hour} calls/hour for {tool_name}"

            calls.append(now)
            self._calls[key] = calls
            return True, ""

    def reset(self, agent_id: str, tool_name: str = "") -> None:
        """Reset rate limit counters for an agent (or specific tool)."""
        if tool_name:
            self._calls.pop(f"{agent_id}:{tool_name}", None)
        else:
            keys = [k for k in self._calls if k.startswith(f"{agent_id}:")]
            for k in keys:
                del self._calls[k]


# Per-tool default limits (conservative for expensive tools)
_TOOL_LIMITS: dict[str, tuple[int, int]] = {
    "web_fetch":    (30, 200),
    "create_image": (10, 50),
    "create_audio": (10, 50),
    "create_video": (5,  20),
    "exec":         (20, 100),
    "browser":      (15, 80),
}

_default_limiter = ToolRateLimiter()


async def check_rate_limit(agent_id: str, tool_name: str) -> tuple[bool, str]:
    """Check rate limit for a tool call using default per-tool limits."""
    limits = _TOOL_LIMITS.get(tool_name)
    if not limits:
        return True, ""  # No limit for other tools
    limiter = ToolRateLimiter(max_per_minute=limits[0], max_per_hour=limits[1])
    return await limiter.check(agent_id, tool_name)

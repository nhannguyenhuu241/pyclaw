"""Session manager — session key parsing and per-session mutex management.

Mirrors Go's internal/sessions/manager.go.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("sessions.manager")

SESSION_KEY_PREFIX = "agent"


def parse_session_key(session_key: str) -> dict:
    """Parse 'agent:{agentID}:{channel}:{userID}' → dict with agent_id, channel, user_id.

    Returns empty strings for missing parts.
    Unknown format (no 'agent:' prefix) returns {"raw": session_key}.
    """
    if not session_key.startswith("agent:"):
        return {"raw": session_key}

    # Strip prefix and split into at most 4 parts: agentID, channel, userID (rest)
    rest = session_key[len("agent:"):]
    parts = rest.split(":", 2)

    agent_id = parts[0] if len(parts) > 0 else ""
    channel = parts[1] if len(parts) > 1 else ""
    user_id = parts[2] if len(parts) > 2 else ""

    return {
        "agent_id": agent_id,
        "channel": channel,
        "user_id": user_id,
    }


def make_session_key(agent_id: str, channel: str, user_id: str) -> str:
    """Build canonical session key: agent:{agentID}:{channel}:{userID}."""
    return f"agent:{agent_id}:{channel}:{user_id}"


def extract_user_id_from_key(session_key: str) -> str:
    """Extract the user_id portion from a session key."""
    parsed = parse_session_key(session_key)
    return parsed.get("user_id", "")


def extract_agent_id_from_key(session_key: str) -> str:
    """Extract the agent_id portion from a session key."""
    parsed = parse_session_key(session_key)
    return parsed.get("agent_id", "")


def extract_channel_from_key(session_key: str) -> str:
    """Extract the channel portion from a session key."""
    parsed = parse_session_key(session_key)
    return parsed.get("channel", "")


class SessionMutexManager:
    """Per-session asyncio.Lock manager — ensures serial execution within a session.

    Mirrors Go's internal/sessions/manager.go SessionMutexManager.
    Each session_key gets its own asyncio.Lock. The lock is created on first
    access and cleaned up when no longer needed.
    """

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._meta_lock = asyncio.Lock()

    def get_lock(self, session_key: str) -> asyncio.Lock:
        """Return existing lock for session_key or create a new one."""
        if session_key not in self._locks:
            self._locks[session_key] = asyncio.Lock()
        return self._locks[session_key]

    async def acquire(self, session_key: str) -> asyncio.Lock:
        """Acquire the lock for session_key and return it."""
        async with self._meta_lock:
            lock = self.get_lock(session_key)
        await lock.acquire()
        return lock

    def release(self, session_key: str) -> None:
        """Release the lock for session_key (no-op if not held)."""
        lock = self._locks.get(session_key)
        if lock is not None:
            try:
                lock.release()
            except RuntimeError:
                # Lock was not acquired — ignore
                logger.warning("session.mutex.release_not_acquired", session_key=session_key)

    def cleanup(self, session_key: str) -> None:
        """Remove lock if no waiters are pending."""
        lock = self._locks.get(session_key)
        if lock is None:
            return
        # Only remove if not locked (no active holder or waiters)
        if not lock.locked():
            del self._locks[session_key]

    def count(self) -> int:
        """Return the number of active locks."""
        return len(self._locks)

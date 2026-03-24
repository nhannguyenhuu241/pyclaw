"""Agent message injection — send mid-run guidance to active sessions.

Mirrors Go internal/agent/inject.go.
InjectionQueue holds at most one pending message per session; newer injections
replace older ones (last-write-wins), consistent with the Go implementation.
"""
from __future__ import annotations

from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("agent.inject")


class InjectionQueue:
    """Per-session queue for injected messages.

    Injected messages are consumed by the agent loop during tool iterations
    to incorporate user guidance without interrupting the current run.

    Only one message is stored per session at a time (last-write-wins).
    """

    def __init__(self) -> None:
        self._messages: dict[str, str] = {}

    def inject(self, session_key: str, message: str) -> None:
        """Store an injected message for session_key, replacing any previous one."""
        self._messages[session_key] = message
        logger.debug("agent.inject.stored", session_key=session_key)

    def consume(self, session_key: str) -> Optional[str]:
        """Return and remove the injected message for session_key, or None."""
        return self._messages.pop(session_key, None)

    def has_injection(self, session_key: str) -> bool:
        """Return True if there is a pending injection for session_key."""
        return session_key in self._messages

    def clear(self, session_key: str) -> None:
        """Discard any pending injection for session_key."""
        self._messages.pop(session_key, None)

    def count_all(self) -> int:
        """Return the total number of sessions with pending injections."""
        return len(self._messages)

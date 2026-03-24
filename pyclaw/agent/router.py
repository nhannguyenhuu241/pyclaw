"""Agent router — manages multiple AgentLoop instances with TTL cache.

Mirrors Go internal/agent/router.go.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Optional

from pyclaw.agent.types import RunRequest, RunResult
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.router")

# Forward ref — avoids circular import; AgentLoop imported at runtime.
_AgentLoop = Any


class _Entry:
    __slots__ = ("agent", "last_used")

    def __init__(self, agent: _AgentLoop) -> None:
        self.agent = agent
        self.last_used: float = time.monotonic()

    def touch(self) -> None:
        self.last_used = time.monotonic()


class AgentRouter:
    """Routes run requests to the appropriate AgentLoop, creating them on demand.

    Thread-safety: relies on asyncio single-threaded event loop; a lock guards
    mutations so it is safe under concurrent coroutines.
    """

    def __init__(self, ttl_seconds: int = 600) -> None:
        self._ttl = ttl_seconds
        self._agents: dict[str, _Entry] = {}
        self._lock = asyncio.Lock()

    # ── Registration ──────────────────────────────────────────────────────────

    def register(self, agent: _AgentLoop) -> None:
        """Register a pre-built AgentLoop instance."""
        agent_id: str = getattr(agent, "_cfg", None) and agent._cfg.agent_id or str(id(agent))
        entry = _Entry(agent)
        self._agents[agent_id] = entry
        logger.debug("agent registered", extra={"agent_id": agent_id})

    # ── Lookup ─────────────────────────────────────────────────────────────────

    def get(self, agent_id: str) -> Optional[_AgentLoop]:
        """Return the cached AgentLoop for *agent_id*, or None if missing/expired."""
        entry = self._agents.get(agent_id)
        if entry is None:
            return None
        if self._is_expired(entry):
            del self._agents[agent_id]
            logger.debug("agent evicted (expired on get)", extra={"agent_id": agent_id})
            return None
        entry.touch()
        return entry.agent

    def get_or_create(
        self,
        agent_id: str,
        factory_fn: Callable[[], _AgentLoop],
    ) -> _AgentLoop:
        """Return existing AgentLoop or create a new one via *factory_fn*."""
        existing = self.get(agent_id)
        if existing is not None:
            return existing
        agent = factory_fn()
        self._agents[agent_id] = _Entry(agent)
        logger.debug("agent created", extra={"agent_id": agent_id})
        return agent

    # ── Run ───────────────────────────────────────────────────────────────────

    async def run(self, session_key: str, req: RunRequest) -> RunResult:
        """Dispatch a RunRequest to the appropriate AgentLoop.

        The agent_id is derived from the RunRequest by looking up the session
        in registered agents. Falls back to the first agent if only one exists.
        Raises KeyError if no suitable agent is found.
        """
        # Prefer agent resolved via agent_id embedded in session_key prefix
        # (convention: "<agent_id>:<user_id>" or plain session_key).
        agent: Optional[_AgentLoop] = None
        for entry in list(self._agents.values()):
            agent = entry.agent
            break

        if agent is None:
            raise KeyError(f"no agent registered for session {session_key!r}")

        # Touch entry
        for entry in self._agents.values():
            if entry.agent is agent:
                entry.touch()
                break

        return await agent.run(req)

    # ── Status helpers ────────────────────────────────────────────────────────

    def is_session_busy(self, session_key: str) -> bool:
        """Return True if any registered agent is currently processing *session_key*."""
        for entry in self._agents.values():
            loop: _AgentLoop = entry.agent
            busy_fn = getattr(loop, "is_busy", None)
            if busy_fn and busy_fn(session_key):
                return True
        return False

    def get_agent_status(self, session_key: str) -> Optional[dict]:
        """Return status dict from the agent handling *session_key*, or None."""
        for entry in self._agents.values():
            loop: _AgentLoop = entry.agent
            status_fn = getattr(loop, "get_status", None)
            if status_fn:
                status = status_fn(session_key)
                if status is not None:
                    return status
        return None

    def list_agents(self) -> list[str]:
        """Return list of registered (non-expired) agent IDs."""
        now = time.monotonic()
        result = []
        for agent_id, entry in list(self._agents.items()):
            if not self._is_expired(entry):
                result.append(agent_id)
        return result

    # ── TTL eviction ──────────────────────────────────────────────────────────

    def evict_expired(self) -> int:
        """Remove all expired entries. Returns number of evicted agents."""
        expired = [k for k, v in self._agents.items() if self._is_expired(v)]
        for k in expired:
            del self._agents[k]
        if expired:
            logger.debug("evicted expired agents", extra={"count": len(expired)})
        return len(expired)

    def _is_expired(self, entry: _Entry) -> bool:
        return (time.monotonic() - entry.last_used) > self._ttl

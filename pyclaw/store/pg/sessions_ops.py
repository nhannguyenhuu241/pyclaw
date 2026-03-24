"""Session in-memory operations mixin — mirrors Go internal/store/pg/sessions_ops.go."""
from __future__ import annotations

import json
from typing import Any, Optional

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.sessions_ops")


class SessionOpsMixin:
    """Mixin for in-memory cache operations on sessions.

    Requires subclass to provide:
        self._cache: dict[str, dict]
        self._pool: asyncpg.Pool
    """

    # ── In-memory helpers ────────────────────────────────────────────────────

    def _cache_get(self, session_key: str) -> Optional[dict]:
        return self._cache.get(session_key)  # type: ignore[attr-defined]

    def _cache_set(self, session_key: str, data: dict) -> None:
        self._cache[session_key] = data  # type: ignore[attr-defined]

    # ── History manipulation (in-memory only) ────────────────────────────────

    def truncate_history(self, session_key: str, keep_last: int) -> None:
        """Trim the in-memory messages list, keeping the last `keep_last` items."""
        entry = self._cache_get(session_key)
        if entry is None:
            return
        messages: list = entry.get("messages") or []
        if len(messages) > keep_last:
            entry["messages"] = messages[-keep_last:]
            self._cache_set(session_key, entry)

    def set_history(self, session_key: str, messages: list) -> None:
        """Replace the in-memory messages list entirely."""
        entry = self._cache_get(session_key)
        if entry is None:
            entry = {}
        entry["messages"] = messages
        self._cache_set(session_key, entry)

    def reset(self, session_key: str) -> None:
        """Clear messages and summary from the in-memory cache."""
        entry = self._cache_get(session_key)
        if entry is None:
            return
        entry["messages"] = []
        entry["summary"] = None
        self._cache_set(session_key, entry)

    # ── Persistent delete ────────────────────────────────────────────────────

    async def delete(self, ctx_or_tenant_id: Any, session_key: str) -> None:
        """Remove session from cache and delete from DB."""
        # Remove from cache
        cache: dict = self._cache  # type: ignore[attr-defined]
        cache.pop(session_key, None)

        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        await pool.execute(
            "DELETE FROM sessions WHERE session_key = $1",
            session_key,
        )
        logger.debug("session deleted", extra={"session_key": session_key})

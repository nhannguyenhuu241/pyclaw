"""Session token tracking mixin — mirrors Go internal/store/pg/sessions_tokens.go."""
from __future__ import annotations

from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.sessions_tokens")


class SessionTokensMixin:
    """Mixin for token/compaction tracking in the in-memory session cache.

    Requires subclass to provide:
        self._cache: dict[str, dict]
    """

    def _cache_get(self, session_key: str) -> Optional[dict]:
        return self._cache.get(session_key)  # type: ignore[attr-defined]

    def _cache_set(self, session_key: str, data: dict) -> None:
        self._cache[session_key] = data  # type: ignore[attr-defined]

    def _ensure(self, session_key: str) -> dict:
        """Return or create the cache entry for the given session."""
        entry = self._cache_get(session_key)
        if entry is None:
            entry = {}
            self._cache_set(session_key, entry)
        return entry

    # ── Token accumulation ────────────────────────────────────────────────────

    def accumulate_tokens(
        self, session_key: str, input_tokens: int, output_tokens: int
    ) -> None:
        """Add to cumulative input/output token counts."""
        entry = self._ensure(session_key)
        entry["input_tokens"] = (entry.get("input_tokens") or 0) + input_tokens
        entry["output_tokens"] = (entry.get("output_tokens") or 0) + output_tokens

    # ── Compaction ────────────────────────────────────────────────────────────

    def increment_compaction(self, session_key: str) -> None:
        """Bump the compaction counter by 1."""
        entry = self._ensure(session_key)
        entry["compaction_count"] = (entry.get("compaction_count") or 0) + 1

    def get_compaction_count(self, session_key: str) -> int:
        """Return current compaction counter (0 if session not cached)."""
        entry = self._cache_get(session_key)
        if entry is None:
            return 0
        return entry.get("compaction_count") or 0

    def get_memory_flush_compaction_count(self, session_key: str) -> int:
        """Return the compaction count at last memory flush (0 if not set)."""
        entry = self._cache_get(session_key)
        if entry is None:
            return 0
        return entry.get("memory_flush_compaction_count") or 0

    def set_memory_flush_done(self, session_key: str) -> None:
        """Record that memory flush completed at the current compaction count."""
        entry = self._ensure(session_key)
        entry["memory_flush_compaction_count"] = entry.get("compaction_count") or 0

    # ── Spawn info ────────────────────────────────────────────────────────────

    def set_spawn_info(self, session_key: str, spawned_by: str, depth: int) -> None:
        """Store parent session key and recursion depth."""
        entry = self._ensure(session_key)
        entry["spawned_by"] = spawned_by
        entry["spawn_depth"] = depth

    # ── Context window ────────────────────────────────────────────────────────

    def set_context_window(self, session_key: str, context_window: int) -> None:
        """Set the model context window size for the session."""
        entry = self._ensure(session_key)
        entry["context_window"] = context_window

    def get_context_window(self, session_key: str) -> int:
        """Return context window size (0 means not set — use agent default)."""
        entry = self._cache_get(session_key)
        if entry is None:
            return 0
        return entry.get("context_window") or 0

    # ── Last prompt tokens ─────────────────────────────────────────────────────

    def set_last_prompt_tokens(
        self, session_key: str, tokens: int, msg_count: int
    ) -> None:
        """Record token count and message count for the most recent prompt."""
        entry = self._ensure(session_key)
        entry["_last_prompt_tokens"] = tokens
        entry["_last_prompt_msg_count"] = msg_count

    def get_last_prompt_tokens(self, session_key: str) -> tuple[int, int]:
        """Return (tokens, msg_count) for the most recent prompt.

        Returns (0, 0) if no data recorded yet.
        """
        entry = self._cache_get(session_key)
        if entry is None:
            return (0, 0)
        return (
            entry.get("_last_prompt_tokens") or 0,
            entry.get("_last_prompt_msg_count") or 0,
        )

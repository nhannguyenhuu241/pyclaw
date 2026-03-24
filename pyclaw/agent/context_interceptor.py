"""Agent context file interceptor — load context files from DB and inject into system prompt.

Mirrors Go's internal/tools/context_file_interceptor.go.

Context files:
  - agent_context_files: shared across all users of an agent (e.g., TOOLS.md, AGENTS.md)
  - user_context_files: per-user overrides (e.g., USER.md with user preferences)

Files are loaded from DB on each request, cached with 60s TTL per agent_id.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.context_interceptor")

_CACHE_TTL = 60.0  # seconds


class ContextFileCache:
    """Simple TTL cache for context files per agent."""
    def __init__(self) -> None:
        self._cache: dict[str, tuple[list[str], float]] = {}

    def get(self, key: str) -> Optional[list[str]]:
        entry = self._cache.get(key)
        if entry and time.monotonic() - entry[1] < _CACHE_TTL:
            return entry[0]
        return None

    def set(self, key: str, files: list[str]) -> None:
        self._cache[key] = (files, time.monotonic())

    def invalidate(self, key: str) -> None:
        self._cache.pop(key, None)


_cache = ContextFileCache()


async def load_context_files(
    pool: Any,
    agent_id: UUID,
    user_id: Optional[str] = None,
) -> list[str]:
    """Load agent-level + user-level context files from DB.

    Returns list of file contents in injection order:
    1. Agent-level files (shared across all users)
    2. User-level files (per-user overrides)
    """
    contents = []

    # ── Agent-level context files ─────────────────────────────────────────────
    cache_key = f"agent:{agent_id}"
    cached = _cache.get(cache_key)
    if cached is not None:
        contents.extend(cached)
    else:
        agent_files = await _load_from_db(pool, "agent_context_files", agent_id=agent_id)
        _cache.set(cache_key, agent_files)
        contents.extend(agent_files)

    # ── User-level context files ──────────────────────────────────────────────
    if user_id:
        user_cache_key = f"agent:{agent_id}:user:{user_id}"
        cached_user = _cache.get(user_cache_key)
        if cached_user is not None:
            contents.extend(cached_user)
        else:
            user_files = await _load_from_db(
                pool, "user_context_files", agent_id=agent_id, user_id=user_id,
            )
            _cache.set(user_cache_key, user_files)
            contents.extend(user_files)

    return contents


_ALLOWED_TABLES = frozenset({"agent_context_files", "user_context_files"})


async def _load_from_db(
    pool: Any,
    table: str,
    agent_id: UUID,
    user_id: Optional[str] = None,
) -> list[str]:
    """Load context file contents from a DB table.

    table MUST be in _ALLOWED_TABLES to prevent SQL injection via f-string interpolation.
    """
    if table not in _ALLOWED_TABLES:
        logger.error("context_interceptor.invalid_table", table=table)
        return []
    try:
        if user_id:
            rows = await pool.fetch(
                f"""SELECT content, file_name FROM {table}
                    WHERE agent_id = $1 AND user_id = $2
                    ORDER BY sort_order ASC, created_at ASC""",
                agent_id, user_id,
            )
        else:
            rows = await pool.fetch(
                f"""SELECT content, file_name FROM {table}
                    WHERE agent_id = $1
                    ORDER BY sort_order ASC, created_at ASC""",
                agent_id,
            )
        contents = []
        for row in rows:
            content = row["content"] or ""
            name = row.get("file_name", "")
            if content.strip():
                if name:
                    contents.append(f"<!-- {name} -->\n{content}")
                else:
                    contents.append(content)
        return contents
    except Exception as exc:
        logger.warning("context_interceptor.load_failed", table=table, error=str(exc))
        return []


def inject_context_files(system_prompt: str, context_files: list[str]) -> str:
    """Inject context file contents into a system prompt.

    Context files are appended after the main system prompt
    as additional context sections.
    """
    if not context_files:
        return system_prompt
    additional = "\n\n".join(f.strip() for f in context_files if f.strip())
    if not additional:
        return system_prompt
    return f"{system_prompt}\n\n---\n\n## Additional Context\n\n{additional}"

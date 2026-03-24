"""Memory flush — runs memory-write tool call before context compaction.

Mirrors Go internal/agent/memoryflush.go (simplified).
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.memoryflush")

DEFAULT_FLUSH_PROMPT = (
    "Pre-compaction memory flush. "
    "Store durable memories now (use memory/YYYY-MM-DD.md; create memory/ if needed). "
    "IMPORTANT: If the file already exists, APPEND new content only. "
    "If nothing to store, reply with NO_REPLY."
)

DEFAULT_FLUSH_SYSTEM_PROMPT = (
    "Pre-compaction memory flush turn. "
    "The session is near auto-compaction; capture durable memories to disk. "
    "You may reply, but usually NO_REPLY is correct."
)

_NO_REPLY_MARKER = "NO_REPLY"


class MemoryFlushSettings:
    """Settings controlling pre-compaction memory flush behaviour."""

    def __init__(
        self,
        enabled: bool = True,
        prompt: str = DEFAULT_FLUSH_PROMPT,
        system_prompt: str = DEFAULT_FLUSH_SYSTEM_PROMPT,
    ) -> None:
        self.enabled = enabled
        self.prompt = prompt
        self.system_prompt = system_prompt

    def __repr__(self) -> str:
        return (
            f"MemoryFlushSettings(enabled={self.enabled}, "
            f"prompt={self.prompt!r:.40}...)"
        )


def resolve_memory_flush_settings(
    compaction_config: Any = None,
) -> Optional[MemoryFlushSettings]:
    """Resolve MemoryFlushSettings from an optional compaction config object.

    Returns None when flushing is explicitly disabled.
    Falls back to defaults when compaction_config is None or missing attributes.
    """
    if compaction_config is None:
        return MemoryFlushSettings()

    # Support both dict-like and attribute-like config objects.
    def _get(key: str, default: Any) -> Any:
        if isinstance(compaction_config, dict):
            return compaction_config.get(key, default)
        return getattr(compaction_config, key, default)

    enabled = _get("memory_flush_enabled", True)
    if not enabled:
        return None

    return MemoryFlushSettings(
        enabled=True,
        prompt=_get("memory_flush_prompt", DEFAULT_FLUSH_PROMPT),
        system_prompt=_get("memory_flush_system_prompt", DEFAULT_FLUSH_SYSTEM_PROMPT),
    )


async def run_memory_flush(
    messages: list[dict],
    provider: Any,
    flush_settings: MemoryFlushSettings,
    workspace: str = "",
) -> tuple[list[dict], bool]:
    """Run one LLM turn requesting memory persistence before compaction.

    Appends the flush prompt as a user turn, calls the provider, then appends
    the assistant response.  If the model replies with NO_REPLY (or fails) the
    original message list is returned unchanged.

    Args:
        messages:       Current conversation messages list (not mutated).
        provider:       Any object with an async ``chat(messages, system)``
                        or ``complete(messages)`` method.
        flush_settings: Active flush configuration.
        workspace:      Optional workspace path hint included in the prompt.

    Returns:
        (updated_messages, did_flush) — did_flush is True when the model
        produced a non-empty, non-NO_REPLY response.
    """
    if not flush_settings.enabled:
        return messages, False

    prompt = flush_settings.prompt
    if workspace:
        prompt = f"{prompt}\nWorkspace: {workspace}"

    flush_turn: dict = {"role": "user", "content": prompt}
    candidate = list(messages) + [flush_turn]

    try:
        # Support providers that expose .chat() or .complete()
        if hasattr(provider, "chat"):
            response = await provider.chat(
                candidate,
                system=flush_settings.system_prompt,
            )
        elif hasattr(provider, "complete"):
            response = await provider.complete(candidate)
        else:
            logger.warning("memory_flush.unsupported_provider", provider=type(provider).__name__)
            return messages, False
    except Exception as exc:
        logger.warning("memory_flush.provider_error", error=str(exc))
        return messages, False

    # Extract text from response
    text: str = ""
    if isinstance(response, str):
        text = response
    elif hasattr(response, "content"):
        content = response.content
        if isinstance(content, list):
            parts = [
                b.get("text", "") if isinstance(b, dict) else str(b)
                for b in content
            ]
            text = "".join(parts)
        else:
            text = str(content or "")
    elif isinstance(response, dict):
        text = response.get("content", "") or ""

    text = text.strip()

    if not text or _NO_REPLY_MARKER in text:
        logger.debug("memory_flush.no_reply")
        return messages, False

    updated = candidate + [{"role": "assistant", "content": text}]
    logger.info("memory_flush.flushed", chars=len(text))
    return updated, True

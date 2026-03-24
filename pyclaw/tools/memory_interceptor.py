"""Memory interceptor — auto-extract and store key facts from conversations.

Mirrors Go's internal/tools/memory_interceptor.go + agent/extractive_memory.go.

After each LLM response, extracts key facts/decisions and stores to memory.
This runs as a post-response hook, not a user-visible tool.
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.memory_interceptor")

# Prompt for extracting key facts from conversation
_EXTRACT_PROMPT = """Extract 3-7 key facts, decisions, or important information from this conversation excerpt.
Format as a bulleted list. Only include information worth remembering for future sessions.
If there's nothing noteworthy, respond with "NOTHING_TO_EXTRACT".

Conversation:
{text}

Key facts:"""

_NOTHING_TOKEN = "NOTHING_TO_EXTRACT"


async def extract_and_store(
    messages: list[Any],
    agent_id: UUID,
    user_id: str,
    session_key: str,
    pool: Any,
    provider: Any,
    model: str = "",
) -> None:
    """Extract key facts from messages and store in memory store.

    Called after agent loop compaction to preserve important context.
    Runs as fire-and-forget background task.
    """
    if not messages or not pool or not provider:
        return

    # Build conversation text for extraction
    lines = []
    for m in messages[-10:]:  # Only look at recent messages
        if m.role == "user":
            lines.append(f"User: {m.content[:500]}")
        elif m.role == "assistant" and m.content:
            lines.append(f"Assistant: {m.content[:500]}")
    if not lines:
        return

    text = "\n".join(lines)

    try:
        from pyclaw.providers.types import ChatRequest, Message
        req = ChatRequest(
            messages=[Message(
                role="user",
                content=_EXTRACT_PROMPT.format(text=text),
            )],
            model=model,
            options={"max_tokens": 512, "temperature": 0.3},
        )
        resp = await asyncio.wait_for(provider.chat(req), timeout=20.0)
        content = resp.content.strip()
        if not content or _NOTHING_TOKEN in content:
            return

        # Store as memory document
        from pyclaw.store.pg.memory import PGMemoryStore
        store = PGMemoryStore(pool)
        await store.upsert_document(
            agent_id=agent_id,
            user_id=user_id or None,
            path=f"memory/extracted/{session_key[:40]}.md",
            content=content,
        )
        logger.debug("memory_interceptor.stored", agent=str(agent_id), chars=len(content))
    except asyncio.TimeoutError:
        logger.debug("memory_interceptor.timeout")
    except Exception as exc:
        logger.debug("memory_interceptor.failed", error=str(exc))


def schedule_extraction(
    messages: list,
    agent_id: UUID,
    user_id: str,
    session_key: str,
    pool: Any,
    provider: Any,
    model: str = "",
) -> None:
    """Schedule memory extraction as a background task (fire and forget)."""
    asyncio.create_task(
        extract_and_store(messages, agent_id, user_id, session_key, pool, provider, model),
        name=f"memory-extract-{session_key[:20]}",
    )

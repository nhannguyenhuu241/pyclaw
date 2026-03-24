"""Session title generator.

Mirrors Go's internal/agent/title_generate.go.
Uses a lightweight LLM call to generate a short session title from user message.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.title_generate")

_TITLE_TIMEOUT = 30.0
_TITLE_SYSTEM = "Generate a short title (max 10 words) for this conversation. Reply with only the title, no quotes."


async def generate_title(
    user_message: str,
    provider: Optional[object] = None,
    model: str = "",
) -> str:
    """Generate a short session title from the first user message.

    Returns empty string on error or if provider not available.
    """
    if not user_message.strip() or not provider:
        return ""
    try:
        from pyclaw.providers.types import ChatRequest, Message
        req = ChatRequest(
            messages=[
                Message(role="system", content=_TITLE_SYSTEM),
                Message(role="user", content=user_message[:300]),
            ],
            model=model,
            options={"max_tokens": 20, "temperature": 0.3},
        )
        resp = await asyncio.wait_for(provider.chat(req), timeout=_TITLE_TIMEOUT)
        title = resp.content.strip().strip('"').strip("'")
        # Truncate to 80 chars
        return title[:80] if title else ""
    except Exception as exc:
        logger.debug("title_generate.failed", error=str(exc))
        return ""


def simple_title(message: str, max_words: int = 8) -> str:
    """Generate a simple title without LLM — first N words of message."""
    words = message.strip().split()
    title = " ".join(words[:max_words])
    if len(words) > max_words:
        title += "..."
    return title[:80]

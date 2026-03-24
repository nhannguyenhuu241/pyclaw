"""Intent classifier — quick intent check when agent is busy.

Mirrors Go's internal/agent/intent_classify.go.

Classifies user message intent when agent is already processing:
- status_query: "what are you doing?", "how far?"
- cancel: "stop", "thôi", "dừng"
- steer: "also add X", "focus on Y"
- new_task: unrelated new request
"""
from __future__ import annotations

import asyncio
from enum import Enum
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.intent_classify")

_CLASSIFY_TIMEOUT = 10.0

# Fast-path cancel keywords (only matched on short messages ≤ 15 chars)
_CANCEL_KEYWORDS = frozenset({
    "stop", "cancel", "abort",
    "thôi", "dừng", "hủy",
    "取消", "停",
    "nevermind", "never mind",
})

# Fast-path status keywords
_STATUS_KEYWORDS = frozenset({
    "status", "progress", "how far", "what are you",
    "đang làm", "bao giờ", "tiến độ",
})

_SYSTEM_PROMPT = """You are an intent classifier. The user sent a message while the AI is busy.
Classify into ONE of: status_query, cancel, steer, new_task
Reply ONLY with the category name."""


class IntentType(str, Enum):
    STATUS_QUERY = "status_query"
    CANCEL = "cancel"
    STEER = "steer"
    NEW_TASK = "new_task"


def _fast_classify(message: str) -> Optional[IntentType]:
    """Fast-path classification without LLM call."""
    msg_lower = message.lower().strip()
    msg_len = len(message)

    # Short message cancel detection
    if msg_len <= 15:
        for kw in _CANCEL_KEYWORDS:
            if kw in msg_lower:
                return IntentType.CANCEL

    # Status query keywords
    for kw in _STATUS_KEYWORDS:
        if kw in msg_lower:
            return IntentType.STATUS_QUERY

    return None


async def classify_intent(
    message: str,
    provider: Optional[object] = None,
    model: str = "",
) -> IntentType:
    """Classify the intent of a user message.

    Uses fast-path keyword matching first, then LLM if unclear.
    """
    if not message.strip():
        return IntentType.NEW_TASK

    # Fast path
    fast = _fast_classify(message)
    if fast is not None:
        return fast

    # LLM classification if provider available
    if provider:
        try:
            from pyclaw.providers.types import ChatRequest, Message
            req = ChatRequest(
                messages=[
                    Message(role="system", content=_SYSTEM_PROMPT),
                    Message(role="user", content=message[:500]),
                ],
                model=model,
                options={"max_tokens": 10, "temperature": 0.0},
            )
            resp = await asyncio.wait_for(provider.chat(req), timeout=_CLASSIFY_TIMEOUT)
            result = resp.content.strip().lower()
            for intent in IntentType:
                if intent.value in result:
                    return intent
        except Exception as exc:
            logger.debug("intent_classify.llm_failed", error=str(exc))

    # Default: treat as new task
    return IntentType.NEW_TASK

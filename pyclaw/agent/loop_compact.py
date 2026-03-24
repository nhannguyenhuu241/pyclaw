"""Context compaction (summarization) — mirrors Go internal/agent/loop_compact.go.

When context exceeds threshold, compact_context() keeps system + last N messages
and optionally replaces the removed middle with an LLM-generated summary.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.loop_compact")

_DEFAULT_SUMMARY_PROMPT = (
    "Provide a concise summary of the conversation below, "
    "preserving key decisions, findings, and context needed for continuation:\n\n"
)


@dataclass
class CompactionResult:
    summary: str
    messages_kept: int
    messages_removed: int
    tokens_saved: int


def _count_chars(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        content = m.get("content") or ""
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    total += len(block.get("text", ""))
        else:
            total += len(str(content))
    return total


def should_compact(
    messages: list[dict],
    context_window: int,
    reserve_tokens: int = 20000,
    max_history_share: float = 0.75,
    token_estimate_fn: Optional[Callable[[list[dict]], int]] = None,
) -> bool:
    """Return True when the message history is using too much of the context window.

    Uses token_estimate_fn if provided, otherwise falls back to chars / 4 heuristic.
    Compaction triggers when estimated tokens exceed context_window * max_history_share.
    """
    if context_window <= 0 or not messages:
        return False

    if token_estimate_fn is not None:
        estimated = token_estimate_fn(messages)
    else:
        estimated = _count_chars(messages) // 4

    threshold = int(context_window * max_history_share) - reserve_tokens
    return estimated > max(threshold, 0)


async def compact_context(
    messages: list[dict],
    provider: Any,  # LLM provider with async chat() method
    max_keep: int = 4,
    summary_prompt: str = "",
) -> CompactionResult:
    """Compact message history by removing middle messages.

    Strategy:
    - Keep system messages (role == "system") untouched.
    - Split non-system messages into [to_remove | to_keep] where to_keep = last max_keep.
    - Walk back the split point to avoid orphaned tool_use / tool_result pairs.
    - Optionally call provider.chat() to generate a summary of removed messages.
    - Return CompactionResult with the compacted list written in-place to `messages`.

    The caller is responsible for replacing its message list:
        result = await compact_context(messages, provider)
        # messages is mutated in-place
    """
    prompt = summary_prompt or _DEFAULT_SUMMARY_PROMPT

    system_msgs = [m for m in messages if m.get("role") == "system"]
    non_system = [m for m in messages if m.get("role") != "system"]

    original_count = len(non_system)

    if original_count <= max_keep + 1:
        # Nothing to compact
        return CompactionResult(
            summary="",
            messages_kept=original_count,
            messages_removed=0,
            tokens_saved=0,
        )

    split = original_count - max_keep

    # Walk back to avoid splitting tool_use / tool_result pairs
    while split > 0:
        m = non_system[split]
        role = m.get("role", "")
        tool_calls = m.get("tool_calls")
        if role == "tool" or (role == "assistant" and tool_calls):
            split -= 1
        else:
            break

    if split <= 0:
        # Cannot safely split — return without compaction
        return CompactionResult(
            summary="",
            messages_kept=original_count,
            messages_removed=0,
            tokens_saved=0,
        )

    to_remove = non_system[:split]
    to_keep = non_system[split:]

    tokens_before = _count_chars(to_remove) // 4
    summary_text = ""

    # Generate summary via LLM if provider is available
    if provider is not None and to_remove:
        lines: list[str] = []
        for m in to_remove:
            role = m.get("role", "")
            content = m.get("content") or ""
            if isinstance(content, list):
                content = " ".join(
                    b.get("text", "") for b in content if isinstance(b, dict)
                )
            if role in ("user", "assistant") and content:
                lines.append(f"{role}: {content}")

        if lines:
            try:
                # Import here to avoid circular dependency
                from pyclaw.providers.types import ChatRequest, Message

                resp = await asyncio.wait_for(
                    provider.chat(ChatRequest(
                        messages=[Message(
                            role="user",
                            content=prompt + "\n".join(lines),
                        )],
                        model=getattr(provider, "default_model", ""),
                        options={"max_tokens": 1024, "temperature": 0.3},
                    )),
                    timeout=30.0,
                )
                summary_text = (resp.content or "").strip()
            except Exception as exc:
                logger.warning("compaction_summary_failed", error=str(exc))

    # Rebuild the messages list in-place
    compacted: list[dict] = []
    if summary_text:
        compacted.append({
            "role": "user",
            "content": "[Summary of earlier conversation]\n" + summary_text,
        })
    compacted.extend(to_keep)

    final_msgs = system_msgs + compacted
    messages.clear()
    messages.extend(final_msgs)

    tokens_after = _count_chars(compacted) // 4
    tokens_saved = max(0, tokens_before - tokens_after)

    logger.info(
        "context_compacted",
        removed=len(to_remove),
        kept=len(to_keep),
        tokens_saved=tokens_saved,
        has_summary=bool(summary_text),
    )

    return CompactionResult(
        summary=summary_text,
        messages_kept=len(to_keep),
        messages_removed=len(to_remove),
        tokens_saved=tokens_saved,
    )

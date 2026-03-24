"""Context pruning — prevents token overflow in the agent loop.

Mirrors Go internal/agent/pruning.go.

Strategy:
  1. Keep system messages untouched.
  2. Always preserve the last `keep_last` non-system messages.
  3. Prune oldest messages first when over budget.
  4. Remove orphaned tool_result blocks (tool_use without a matching tool_result).
"""
from __future__ import annotations

from typing import Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.pruning")

_DEFAULT_KEEP_LAST = 4


def _count_tokens_approx(messages: list[dict]) -> int:
    """Very rough token estimator: ~4 chars per token."""
    total = 0
    for m in messages:
        content = m.get("content") or ""
        if isinstance(content, str):
            total += len(content) // 4
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    total += len(str(block.get("text") or "")) // 4
    return total


def remove_orphaned_tool_results(messages: list[dict]) -> list[dict]:
    """Remove tool_result content blocks that have no matching tool_use block.

    Anthropic's API rejects messages where a tool_result references a
    tool_use_id that is not present in the preceding assistant messages.
    This function scans the message list and strips those orphans.
    """
    # Collect all tool_use ids present in the conversation
    tool_use_ids: set[str] = set()
    for msg in messages:
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tid = block.get("id")
                if tid:
                    tool_use_ids.add(tid)

    cleaned: list[dict] = []
    for msg in messages:
        content = msg.get("content")
        if not isinstance(content, list):
            cleaned.append(msg)
            continue

        new_blocks = []
        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_result"
                and block.get("tool_use_id") not in tool_use_ids
            ):
                logger.debug(
                    "pruning.orphan_tool_result",
                    extra={"tool_use_id": block.get("tool_use_id")},
                )
                continue
            new_blocks.append(block)

        if new_blocks:
            cleaned.append({**msg, "content": new_blocks})
        # Omit messages that become empty after stripping orphans

    return cleaned


def prune_messages(
    messages: list[dict],
    max_tokens: int,
    keep_last: int = _DEFAULT_KEEP_LAST,
    token_counter: Optional[Callable[[list[dict]], int]] = None,
) -> list[dict]:
    """Prune the message list to fit within *max_tokens*.

    Args:
        messages: Full conversation history (excluding system prompt — pass
            only human/assistant turns here).
        max_tokens: Hard token budget for the messages slice.
        keep_last: Always preserve at least this many tail messages.
        token_counter: Optional callable ``(messages) -> int`` that returns
            the token count.  Falls back to the built-in approximation.

    Returns:
        Pruned message list that fits within *max_tokens*.
    """
    counter = token_counter or _count_tokens_approx

    # Fast path: already fits
    if counter(messages) <= max_tokens:
        return messages

    # Separate system messages from conversation turns
    system_msgs = [m for m in messages if m.get("role") == "system"]
    turns = [m for m in messages if m.get("role") != "system"]

    # Guard: always keep last `keep_last` turns
    protected_tail = turns[-keep_last:] if len(turns) >= keep_last else turns[:]
    prunable = turns[: max(0, len(turns) - keep_last)]

    # Prune oldest turns one at a time until budget is satisfied
    while prunable and counter(system_msgs + prunable + protected_tail) > max_tokens:
        removed = prunable.pop(0)
        logger.debug(
            "pruning.message_removed",
            extra={"role": removed.get("role"), "remaining": len(prunable)},
        )

    result = system_msgs + prunable + protected_tail

    # Final cleanup: remove orphaned tool_results that may have been exposed
    result = remove_orphaned_tool_results(result)

    final_tokens = counter(result)
    logger.info(
        "pruning.done",
        extra={
            "original": len(messages),
            "pruned": len(result),
            "tokens": final_tokens,
            "budget": max_tokens,
        },
    )
    return result

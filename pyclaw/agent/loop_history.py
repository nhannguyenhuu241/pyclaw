"""Session history helpers — mirrors Go internal/agent/loop_history.go.

Utility functions for building LLM-ready message lists, estimating token
counts, and truncating oversized tool results.
"""
from __future__ import annotations

from typing import Any, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.loop_history")

_CHARS_PER_TOKEN = 4  # conservative heuristic: 1 token ≈ 4 chars


def estimate_token_count(messages: list[dict]) -> int:
    """Estimate total token count for a list of messages.

    Heuristic: total character count / 4.
    Handles both plain string content and list-of-blocks (Anthropic format).
    """
    total_chars = 0
    for m in messages:
        content = m.get("content") or ""
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    total_chars += len(block.get("text", ""))
                    total_chars += len(str(block.get("input", "")))
        else:
            total_chars += len(str(content))

        # Include tool call arguments in the estimate
        for tc in m.get("tool_calls") or []:
            if isinstance(tc, dict):
                total_chars += len(str(tc.get("function", {}).get("arguments", "")))
                total_chars += len(tc.get("function", {}).get("name", ""))

    return total_chars // _CHARS_PER_TOKEN


def truncate_tool_results(
    messages: list[dict],
    max_chars_per_result: int = 8000,
) -> list[dict]:
    """Return a copy of messages with oversized tool_result content truncated.

    Truncated messages get a trailing note so the LLM knows output was cut.
    Only messages with role 'tool' are modified.
    """
    result: list[dict] = []
    for m in messages:
        if m.get("role") != "tool":
            result.append(m)
            continue

        content = m.get("content") or ""
        if isinstance(content, str) and len(content) > max_chars_per_result:
            truncated = content[:max_chars_per_result]
            truncated += f"\n[...output truncated at {max_chars_per_result} chars]"
            result.append({**m, "content": truncated})
        elif isinstance(content, list):
            # List-of-blocks format (Anthropic tool_result)
            new_blocks: list[Any] = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                    if len(text) > max_chars_per_result:
                        text = text[:max_chars_per_result] + \
                               f"\n[...output truncated at {max_chars_per_result} chars]"
                        new_blocks.append({**block, "text": text})
                    else:
                        new_blocks.append(block)
                else:
                    new_blocks.append(block)
            result.append({**m, "content": new_blocks})
        else:
            result.append(m)

    return result


def build_messages_for_llm(
    session_messages: list[dict],
    system_prompt: str,
    user_message: str,
    max_context: int = 200000,
    keep_last: int = 4,
) -> list[dict]:
    """Assemble the final message list to send to the LLM.

    Steps:
    1. Start with system prompt (if provided).
    2. Truncate tool results to avoid oversized payloads.
    3. Trim history if token estimate exceeds max_context, keeping last keep_last pairs.
    4. Append the new user message.
    """
    messages: list[dict] = []

    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    history = truncate_tool_results(session_messages)

    # Trim history if it would exceed context budget
    # Reserve ~20% of context for the new message + response
    budget = int(max_context * 0.80)
    if estimate_token_count(history) > budget:
        # Keep the last keep_last user/assistant exchanges (2 * keep_last messages)
        window = keep_last * 2
        if len(history) > window:
            history = history[-window:]

        # Walk back to avoid orphaned tool pairs at the start
        while history and history[0].get("role") == "tool":
            history = history[1:]

    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    return messages

"""Parse <think>...</think> tags from LLM output.

Mirrors Go internal/channels/think_tag_parser.go.
Handles incomplete tags gracefully (streaming scenarios).
"""
from __future__ import annotations

import re

_THINK_PATTERN = re.compile(r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE)
_OPEN_TAG = re.compile(r"<think>", re.IGNORECASE)


def strip_think_tags(text: str) -> tuple[str, str]:
    """Remove <think>...</think> blocks from LLM response.

    Returns (main_content, thinking_content).
    Handles incomplete tags (streaming): if an opening <think> exists without
    a closing </think>, everything from the opening tag onward is treated as
    in-progress thinking and stripped from main_content.
    """
    if not text:
        return text, ""

    thinking_parts: list[str] = []

    # Extract all complete <think>...</think> blocks
    def _collect(m: re.Match) -> str:
        thinking_parts.append(m.group(1))
        return ""

    main = _THINK_PATTERN.sub(_collect, text)

    # Handle incomplete opening tag (streaming)
    match = _OPEN_TAG.search(main)
    if match:
        # Everything from the open tag to end is partial thinking
        partial = main[match.start() + len(match.group(0)):]
        thinking_parts.append(partial)
        main = main[: match.start()]

    thinking = "\n".join(thinking_parts).strip()
    return main.strip(), thinking


def extract_thinking(text: str) -> str:
    """Extract just the thinking content from <think> tags."""
    _, thinking = strip_think_tags(text)
    return thinking

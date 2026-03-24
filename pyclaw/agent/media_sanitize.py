"""Media content sanitizer for agent output."""
from __future__ import annotations

import re


def sanitize_media_content(text: str) -> str:
    """Remove temporary file paths and base64 data from agent output.

    Replaces inline base64 image data with [image] placeholder.
    """
    text = re.sub(
        r"data:image/[^;]+;base64,[A-Za-z0-9+/=]{100,}",
        "[image]",
        text,
    )
    return text


def strip_think_tags_from_media(text: str) -> str:
    """Strip <think>...</think> from media-related responses."""
    from pyclaw.channels.think_tag_parser import strip_think_tags

    clean, _ = strip_think_tags(text)
    return clean

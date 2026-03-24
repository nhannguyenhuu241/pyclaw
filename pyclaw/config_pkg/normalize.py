"""Agent ID normalization — mirrors Go internal/config/normalize.go."""
from __future__ import annotations

import re

DEFAULT_AGENT_ID = "default"

_VALID_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_INVALID_CHARS = re.compile(r"[^a-z0-9_-]+")
_LEADING_DASH = re.compile(r"^-+")
_TRAILING_DASH = re.compile(r"-+$")


def normalize_agent_id(name: str) -> str:
    """Convert a user-provided name into a valid agent ID.

    - Lowercase, max 64 chars
    - Only [a-z0-9_-] allowed
    - Invalid chars replaced with "-"
    - Leading/trailing dashes stripped
    - Empty result defaults to "default"
    """
    trimmed = name.strip()
    if not trimmed:
        return DEFAULT_AGENT_ID

    lower = trimmed.lower()
    if _VALID_ID.match(lower):
        return lower

    result = _INVALID_CHARS.sub("-", lower)
    result = _LEADING_DASH.sub("", result)
    result = _TRAILING_DASH.sub("", result)

    if len(result) > 64:
        result = result[:64]

    return result or DEFAULT_AGENT_ID

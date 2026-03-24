"""Bootstrap content truncation utilities."""
from __future__ import annotations


def truncate_to_tokens(content: str, max_tokens: int = 8000) -> str:
    """Truncate content to approximately max_tokens tokens (chars/4 estimate)."""
    max_chars = max_tokens * 4
    if len(content) <= max_chars:
        return content
    return content[:max_chars] + "\n\n[... truncated ...]"


def truncate_system_prompt(prompt: str, max_chars: int = 32000) -> str:
    if len(prompt) <= max_chars:
        return prompt
    return prompt[:max_chars] + "\n\n[... truncated ...]"

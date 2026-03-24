"""JSON Schema cleaner — strip unsupported fields per provider.

Mirrors Go's internal/providers/schema_cleaner.go.
Different LLM providers reject different JSON Schema fields.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

# Fields that some providers don't support in tool parameter schemas
_ANTHROPIC_UNSUPPORTED = frozenset({"default", "examples", "$schema", "$id"})
_OPENAI_UNSUPPORTED = frozenset({"$schema", "$id", "examples"})
_GEMINI_UNSUPPORTED = frozenset({"default", "examples", "$schema", "$id", "title"})


def clean_schema(schema: dict[str, Any], provider_type: str) -> dict[str, Any]:
    """Remove unsupported JSON Schema fields for a given provider."""
    if not schema:
        return schema
    unsupported = {
        "anthropic": _ANTHROPIC_UNSUPPORTED,
        "openai": _OPENAI_UNSUPPORTED,
        "openai_compat": _OPENAI_UNSUPPORTED,
        "gemini": _GEMINI_UNSUPPORTED,
        "dashscope": _OPENAI_UNSUPPORTED,
        "ollama": _OPENAI_UNSUPPORTED,
        "codex": _OPENAI_UNSUPPORTED,
    }.get(provider_type, frozenset())

    return _strip_fields(deepcopy(schema), unsupported)


def _strip_fields(obj: Any, fields: frozenset) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_fields(v, fields)
            for k, v in obj.items()
            if k not in fields
        }
    if isinstance(obj, list):
        return [_strip_fields(item, fields) for item in obj]
    return obj

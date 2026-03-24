"""Credential presets — named credential bundles for common services."""
from __future__ import annotations
from typing import Optional

PRESET_OPENAI = "openai"
PRESET_ANTHROPIC = "anthropic"
PRESET_GEMINI = "gemini"

_PRESETS: dict[str, dict[str, str]] = {}

def register_preset(name: str, credentials: dict[str, str]) -> None:
    _PRESETS[name] = credentials

def get_preset(name: str) -> Optional[dict[str, str]]:
    return _PRESETS.get(name)

def list_presets() -> list[str]:
    return list(_PRESETS.keys())

__all__ = ["register_preset", "get_preset", "list_presets", "PRESET_OPENAI"]

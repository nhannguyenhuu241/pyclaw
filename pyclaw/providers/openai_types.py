"""OpenAI response types."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class OpenAIChoice:
    message: dict = field(default_factory=dict)
    finish_reason: str = ""

@dataclass
class OpenAIUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

@dataclass
class OpenAIResponse:
    choices: list[OpenAIChoice] = field(default_factory=list)
    usage: Optional[OpenAIUsage] = None
    model: str = ""

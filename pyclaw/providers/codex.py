"""Codex provider — OpenAI Codex / o-series models.

Mirrors Go's internal/providers/codex.go.
Codex uses the same OpenAI API but with different request parameters.
"""
from __future__ import annotations

from typing import AsyncIterator

from pyclaw.providers.openai_compat import OpenAICompatProvider
from pyclaw.providers.types import ChatRequest, ChatResponse


class CodexProvider(OpenAICompatProvider):
    """OpenAI Codex provider with Codex-specific defaults."""

    def __init__(self, api_key: str, base_url: str = "") -> None:
        super().__init__(
            api_key=api_key,
            base_url=base_url or "https://api.openai.com/v1",
            provider_name="codex",
        )

    @property
    def name(self) -> str:
        return "codex"

    def _build_request_body(self, request: ChatRequest) -> dict:
        body = super()._build_request_body(request)
        # Codex / o-series models use max_completion_tokens instead of max_tokens
        if "max_tokens" in body:
            body["max_completion_tokens"] = body.pop("max_tokens")
        # o-series models don't support temperature
        body.pop("temperature", None)
        return body

"""DashScope provider (Alibaba Qwen) — OpenAI-compat with streaming restriction.

Mirrors Go's providers/dashscope.go.
Critical: DashScope does NOT support tools + streaming simultaneously.
When tools are present, chat_stream falls back to non-streaming chat().
"""
from __future__ import annotations

from typing import AsyncIterator

from pyclaw.providers.openai_compat import OpenAICompatProvider
from pyclaw.providers.retry import RetryConfig, DEFAULT_RETRY
from pyclaw.providers.types import ChatRequest, ChatResponse, StreamChunk

_DEFAULT_BASE = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
_DEFAULT_MODEL = "qwen3-max"

# Models that accept enable_thinking / thinking_budget
_THINKING_MODELS = {
    "qwen3.5-plus", "qwen3.5-turbo",
    "qwen3-max",
    "qwen3-235b-a22b", "qwen3-32b", "qwen3-14b", "qwen3-8b",
}


class DashScopeProvider(OpenAICompatProvider):
    """DashScope wraps OpenAI-compat with tool+stream restriction."""

    def __init__(
        self,
        api_key: str,
        base_url: str = _DEFAULT_BASE,
        default_model: str = _DEFAULT_MODEL,
        retry: RetryConfig = DEFAULT_RETRY,
    ):
        super().__init__(
            api_key=api_key,
            base_url=base_url or _DEFAULT_BASE,
            default_model=default_model or _DEFAULT_MODEL,
            provider_name="dashscope",
            retry=retry,
        )

    def name(self) -> str:
        return "dashscope"

    def supports_thinking(self, model: str = "") -> bool:
        return (model or self._default_model) in _THINKING_MODELS

    async def chat_stream(
        self,
        request: ChatRequest,
        timeout: float = 300.0,
    ) -> AsyncIterator[StreamChunk]:
        """DashScope does not support tools + streaming simultaneously.
        Falls back to non-streaming when tools are present.
        """
        if request.tools:
            # Fall back: call non-streaming, then yield as single chunk
            response = await self.chat(request, timeout=timeout)
            if response.content:
                yield StreamChunk(content=response.content)
            yield StreamChunk(done=True)
            return

        async for chunk in super().chat_stream(request, timeout=timeout):
            yield chunk

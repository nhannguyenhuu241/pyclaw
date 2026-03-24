"""Gemini provider — Google generative AI via OpenAI-compat endpoint.

Mirrors Go's providers/openai_gemini.go.
Google exposes an OpenAI-compatible API at generativelanguage.googleapis.com.
Authentication uses ?key=API_KEY query param instead of Bearer header.
"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from pyclaw.providers.openai_compat import OpenAICompatProvider, _build_request_body, _parse_response
from pyclaw.providers.retry import DEFAULT_RETRY, RetryConfig, retry_async
from pyclaw.providers.types import ChatRequest, ChatResponse, StreamChunk
import json

_DEFAULT_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"
_DEFAULT_MODEL = "gemini-2.5-pro"


class GeminiProvider(OpenAICompatProvider):
    """Gemini uses API key as query param, not Bearer token."""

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
            provider_name="gemini",
            retry=retry,
        )

    def name(self) -> str:
        return "gemini"

    def _headers(self) -> dict:
        # Gemini uses API key in query param; Authorization header still sent for compat
        return {"Content-Type": "application/json"}

    def _url(self, path: str) -> str:
        return f"{self._base_url}{path}?key={self._api_key}"

    async def chat(self, request: ChatRequest, timeout: float = 120.0) -> ChatResponse:
        model = request.model or self._default_model
        body = _build_request_body(request, model)

        async def _do():
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    self._url("/chat/completions"),
                    headers=self._headers(),
                    json=body,
                )
                resp.raise_for_status()
                return _parse_response(resp.json())

        return await retry_async(_do, self._retry)

    async def chat_stream(
        self,
        request: ChatRequest,
        timeout: float = 300.0,
    ) -> AsyncIterator[StreamChunk]:
        model = request.model or self._default_model
        body = {**_build_request_body(request, model), "stream": True}

        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                self._url("/chat/completions"),
                headers=self._headers(),
                json=body,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        if raw == "[DONE]":
                            yield StreamChunk(done=True)
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    choice = (event.get("choices") or [{}])[0]
                    delta = choice.get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield StreamChunk(content=content)
                    if choice.get("finish_reason"):
                        yield StreamChunk(done=True)
                        return

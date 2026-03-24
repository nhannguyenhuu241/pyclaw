"""OpenAI-compatible provider — covers OpenRouter, DeepSeek, Groq, Ollama, etc.

Mirrors Go's providers/openai.go.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Optional

import httpx

from pyclaw.providers.retry import DEFAULT_RETRY, RetryConfig, retry_async
from pyclaw.providers.types import (
    ChatRequest, ChatResponse, Message,
    StreamChunk, ToolCall, Usage,
)

_DEFAULT_TIMEOUT = 120.0
_STREAM_TIMEOUT = 300.0


def _to_openai_messages(messages: list[Message]) -> list[dict]:
    result: list[dict] = []
    for msg in messages:
        if msg.role in ("system", "user", "assistant") and not msg.tool_calls:
            content: Any = msg.content
            if msg.images:
                content = []
                for img in msg.images:
                    content.append({
                        "type": "image_url",
                        "image_url": {"url": f"data:{img.mime_type};base64,{img.data}"},
                    })
                if msg.content:
                    content.append({"type": "text", "text": msg.content})
            result.append({"role": msg.role, "content": content})

        elif msg.role == "assistant" and msg.tool_calls:
            result.append({
                "role": "assistant",
                "content": msg.content or None,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                    for tc in msg.tool_calls
                ],
            })

        elif msg.role == "tool":
            result.append({
                "role": "tool",
                "tool_call_id": msg.tool_call_id,
                "content": msg.content,
            })

    return result


def _build_request_body(req: ChatRequest, model: str) -> dict:
    body: dict[str, Any] = {
        "model": model,
        "messages": _to_openai_messages(req.messages),
        "max_tokens": int(req.options.get("max_tokens", 8192)),
    }

    temp = req.options.get("temperature")
    if temp is not None:
        body["temperature"] = float(temp)

    if req.tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t.function.name,
                    "description": t.function.description,
                    "parameters": t.function.parameters,
                },
            }
            for t in req.tools
        ]
        body["tool_choice"] = "auto"

    return body


def _parse_response(data: dict) -> ChatResponse:
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message", {})

    content = msg.get("content") or ""
    finish_reason = choice.get("finish_reason", "stop")

    tool_calls: list[ToolCall] = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        try:
            args = json.loads(fn.get("arguments", "{}"))
        except Exception:
            args = {}
        tool_calls.append(ToolCall(id=tc.get("id", ""), name=fn.get("name", ""), arguments=args))

    if tool_calls:
        finish_reason = "tool_calls"

    usage_data = data.get("usage", {})
    usage = Usage(
        prompt_tokens=usage_data.get("prompt_tokens", 0),
        completion_tokens=usage_data.get("completion_tokens", 0),
        total_tokens=usage_data.get("total_tokens", 0),
    )

    return ChatResponse(content=content, tool_calls=tool_calls, finish_reason=finish_reason, usage=usage)


class OpenAICompatProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        default_model: str = "gpt-4o",
        provider_name: str = "openai",
        retry: RetryConfig = DEFAULT_RETRY,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._default_model = default_model
        self._provider_name = provider_name
        self._retry = retry

    def name(self) -> str:
        return self._provider_name

    def default_model(self) -> str:
        return self._default_model

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def chat(self, request: ChatRequest, timeout: float = _DEFAULT_TIMEOUT) -> ChatResponse:
        model = request.model or self._default_model
        body = _build_request_body(request, model)

        async def _do():
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers=self._headers(),
                    json=body,
                )
                resp.raise_for_status()
                return _parse_response(resp.json())

        return await retry_async(_do, self._retry)

    async def chat_stream(
        self,
        request: ChatRequest,
        timeout: float = _STREAM_TIMEOUT,
    ) -> AsyncIterator[StreamChunk]:
        model = request.model or self._default_model
        body = {**_build_request_body(request, model), "stream": True}

        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{self._base_url}/chat/completions",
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

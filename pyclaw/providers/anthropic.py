"""Anthropic provider — native HTTP + SSE streaming.

Mirrors Go's providers/anthropic.go + anthropic_stream.go + anthropic_request.go.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Optional

import httpx

from pyclaw.providers.retry import DEFAULT_RETRY, RetryConfig, retry_async
from pyclaw.providers.types import (
    ChatRequest, ChatResponse, ImageContent, Message,
    StreamChunk, ToolCall, Usage,
)

_DEFAULT_MODEL = "claude-sonnet-4-6"
_API_BASE = "https://api.anthropic.com/v1"
_API_VERSION = "2023-06-01"
_DEFAULT_TIMEOUT = 120.0
_STREAM_TIMEOUT = 300.0

_MODEL_ALIASES = {
    "opus": "claude-opus-4-6",
    "sonnet": "claude-sonnet-4-6",
    "haiku": "claude-haiku-4-5-20251001",
}


def _resolve_model(model: str, default: str) -> str:
    if not model:
        return default
    return _MODEL_ALIASES.get(model, model)


def _build_content_blocks(msg: Message) -> list[dict]:
    """Convert a Message into Anthropic content blocks."""
    blocks: list[dict] = []

    # Images first
    for img in msg.images:
        blocks.append({
            "type": "image",
            "source": {"type": "base64", "media_type": img.mime_type, "data": img.data},
        })

    # Text content
    if msg.content:
        blocks.append({"type": "text", "text": msg.content})

    return blocks if blocks else [{"type": "text", "text": ""}]


def _to_anthropic_messages(messages: list[Message]) -> tuple[Optional[str], list[dict]]:
    """Split messages into system prompt + conversation turns.

    Returns (system_prompt, anthropic_messages).
    """
    system_prompt: Optional[str] = None
    turns: list[dict] = []

    for msg in messages:
        if msg.role == "system":
            # Anthropic uses a separate system field
            system_prompt = (system_prompt + "\n\n" + msg.content) if system_prompt else msg.content
            continue

        if msg.role == "assistant":
            # Use raw_assistant_content if present (preserves thinking blocks)
            if msg.raw_assistant_content is not None:
                try:
                    raw = (msg.raw_assistant_content
                           if isinstance(msg.raw_assistant_content, list)
                           else json.loads(msg.raw_assistant_content))
                    turns.append({"role": "assistant", "content": raw})
                    continue
                except Exception:
                    pass
            # Build standard assistant message
            blocks: list[dict] = []
            if msg.thinking:
                blocks.append({"type": "thinking", "thinking": msg.thinking})
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            for tc in msg.tool_calls:
                blocks.append({
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.name,
                    "input": tc.arguments,
                })
            turns.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
            continue

        if msg.role == "tool":
            # Tool result
            turns.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": msg.tool_call_id,
                    "content": msg.content,
                    "is_error": msg.is_error,
                }],
            })
            continue

        # user
        content = _build_content_blocks(msg)
        turns.append({"role": "user", "content": content})

    return system_prompt, turns


def _build_request_body(req: ChatRequest, resolved_model: str) -> dict:
    system_prompt, turns = _to_anthropic_messages(req.messages)

    body: dict[str, Any] = {
        "model": resolved_model,
        "max_tokens": int(req.options.get("max_tokens", 8192)),
        "messages": turns,
    }

    if system_prompt:
        body["system"] = system_prompt

    temp = req.options.get("temperature")
    if temp is not None:
        body["temperature"] = float(temp)

    # Tools
    if req.tools:
        body["tools"] = [
            {
                "name": t.function.name,
                "description": t.function.description,
                "input_schema": t.function.parameters,
            }
            for t in req.tools
        ]
        body["tool_choice"] = {"type": "auto"}

    # Extended thinking
    thinking_budget = req.options.get("thinking_budget")
    if thinking_budget and int(thinking_budget) > 0:
        body["thinking"] = {"type": "enabled", "budget_tokens": int(thinking_budget)}
        body.pop("temperature", None)  # thinking and temperature are mutually exclusive

    return body


def _parse_response(data: dict) -> ChatResponse:
    content = ""
    thinking = ""
    tool_calls: list[ToolCall] = []
    raw_blocks = data.get("content", [])

    for block in raw_blocks:
        btype = block.get("type", "")
        if btype == "text":
            content += block.get("text", "")
        elif btype == "thinking":
            thinking += block.get("thinking", "")
        elif btype == "tool_use":
            tool_calls.append(ToolCall(
                id=block.get("id", ""),
                name=block.get("name", ""),
                arguments=block.get("input", {}),
            ))

    stop_reason = data.get("stop_reason", "stop")
    finish_reason = "tool_calls" if stop_reason == "tool_use" else stop_reason

    usage_data = data.get("usage", {})
    usage = Usage(
        prompt_tokens=usage_data.get("input_tokens", 0),
        completion_tokens=usage_data.get("output_tokens", 0),
        total_tokens=usage_data.get("input_tokens", 0) + usage_data.get("output_tokens", 0),
        cache_creation_input_tokens=usage_data.get("cache_creation_input_tokens", 0),
        cache_read_input_tokens=usage_data.get("cache_read_input_tokens", 0),
    )

    return ChatResponse(
        content=content,
        thinking=thinking,
        tool_calls=tool_calls,
        finish_reason=finish_reason,
        usage=usage,
        raw_assistant_content=raw_blocks,
    )


class AnthropicProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str = _API_BASE,
        default_model: str = _DEFAULT_MODEL,
        retry: RetryConfig = DEFAULT_RETRY,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._default_model = default_model
        self._retry = retry

    def name(self) -> str:
        return "anthropic"

    def default_model(self) -> str:
        return self._default_model

    def _headers(self) -> dict:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": _API_VERSION,
            "content-type": "application/json",
        }

    async def chat(self, request: ChatRequest, timeout: float = _DEFAULT_TIMEOUT) -> ChatResponse:
        model = _resolve_model(request.model or self._default_model, self._default_model)
        body = _build_request_body(request, model)

        async def _do():
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    f"{self._base_url}/messages",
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
        model = _resolve_model(request.model or self._default_model, self._default_model)
        body = {**_build_request_body(request, model), "stream": True}

        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{self._base_url}/messages",
                headers=self._headers(),
                json=body,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    etype = event.get("type", "")

                    if etype == "content_block_delta":
                        delta = event.get("delta", {})
                        dtype = delta.get("type", "")
                        if dtype == "text_delta":
                            yield StreamChunk(content=delta.get("text", ""))
                        elif dtype == "thinking_delta":
                            yield StreamChunk(thinking=delta.get("thinking", ""))

                    elif etype == "message_stop":
                        yield StreamChunk(done=True)
                        return

"""Provider types — mirrors Go's internal/providers/types.go."""
from __future__ import annotations

from datetime import datetime
from typing import Any, AsyncIterator, Optional, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImageContent(BaseModel):
    mime_type: str
    data: str  # base64


class MediaRef(BaseModel):
    id: str
    mime_type: str
    kind: str  # "image", "video", "audio", "document"
    path: str = ""


class ToolCall(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, str] = Field(default_factory=dict)


class ToolFunctionSchema(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class ToolDefinition(BaseModel):
    type: str = "function"
    function: ToolFunctionSchema


class Message(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    role: str  # "system", "user", "assistant", "tool"
    content: str = ""
    thinking: str = ""
    images: list[ImageContent] = Field(default_factory=list)
    media_refs: list[MediaRef] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str = ""
    is_error: bool = False
    phase: str = ""
    raw_assistant_content: Any = Field(default=None, exclude=True)
    created_at: Optional[datetime] = None


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cache_creation_tokens: int = Field(0, alias="cache_creation_input_tokens")
    cache_read_tokens: int = Field(0, alias="cache_read_input_tokens")
    thinking_tokens: int = 0

    model_config = ConfigDict(populate_by_name=True)


class ChatRequest(BaseModel):
    messages: list[Message]
    tools: list[ToolDefinition] = Field(default_factory=list)
    model: str = ""
    options: dict[str, Any] = Field(default_factory=dict)


class StreamChunk(BaseModel):
    content: str = ""
    thinking: str = ""
    done: bool = False


class ChatResponse(BaseModel):
    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str = "stop"  # "stop", "tool_calls", "length"
    usage: Optional[Usage] = None
    phase: str = ""
    raw_assistant_content: Any = Field(default=None, exclude=True)


# ── Provider Protocol ──────────────────────────────────────────────────────────

class Provider(Protocol):
    def name(self) -> str: ...
    def default_model(self) -> str: ...

    async def chat(
        self,
        request: ChatRequest,
        timeout: float = 120.0,
    ) -> ChatResponse: ...

    async def chat_stream(
        self,
        request: ChatRequest,
        timeout: float = 300.0,
    ) -> AsyncIterator[StreamChunk]: ...

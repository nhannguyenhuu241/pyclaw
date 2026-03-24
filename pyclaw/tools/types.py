"""Tool interface and types — mirrors Go internal/tools/types.go."""
from __future__ import annotations

from typing import Any, Optional, Protocol, runtime_checkable


@runtime_checkable
class Tool(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    def parameters(self) -> dict[str, Any]: ...

    async def execute(self, args: dict[str, Any]) -> Any: ...


class ToolResult:
    """Unified tool result — richer than registry.ToolResult, mirrors Go ToolResult."""

    def __init__(
        self,
        for_llm: str = "",
        for_user: str = "",
        is_error: bool = False,
        silent: bool = False,
        async_result: bool = False,
    ) -> None:
        self.for_llm = for_llm
        self.for_user = for_user
        self.is_error = is_error
        self.silent = silent
        self.async_result = async_result
        self.deliverable: str = ""   # primary work output
        self.usage: Optional[dict] = None  # token usage from internal LLM calls

    def __repr__(self) -> str:
        return (
            f"ToolResult(for_llm={self.for_llm!r}, is_error={self.is_error}, "
            f"silent={self.silent}, async_result={self.async_result})"
        )


def new_result(for_llm: str) -> ToolResult:
    """Standard successful result visible to the LLM."""
    return ToolResult(for_llm=for_llm)


def error_result(message: str) -> ToolResult:
    """Error result — LLM sees the error message."""
    return ToolResult(for_llm=message, is_error=True)


def silent_result(for_llm: str) -> ToolResult:
    """Silent result — processed by LLM but not shown to user."""
    return ToolResult(for_llm=for_llm, silent=True)


def user_result(content: str) -> ToolResult:
    """Result surfaced directly to the user."""
    return ToolResult(for_llm=content, for_user=content)


def async_result(message: str) -> ToolResult:
    """Async result — tool work continues in background."""
    return ToolResult(for_llm=message, async_result=True)

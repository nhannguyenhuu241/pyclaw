"""Tool Protocol + Registry — mirrors Go's tools/registry.go."""
from __future__ import annotations

import asyncio
from typing import Any, Protocol, runtime_checkable

from pyclaw.providers.types import ToolDefinition, ToolFunctionSchema


class ToolResult:
    def __init__(self, content: str, is_error: bool = False):
        self.content = content
        self.is_error = is_error

    @classmethod
    def ok(cls, content: str) -> "ToolResult":
        return cls(content=content, is_error=False)

    @classmethod
    def error(cls, message: str) -> "ToolResult":
        return cls(content=message, is_error=True)


@runtime_checkable
class Tool(Protocol):
    def tool_name(self) -> str: ...
    def tool_description(self) -> str: ...
    def tool_schema(self) -> dict[str, Any]: ...
    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.tool_name()] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def definitions(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                type="function",
                function=ToolFunctionSchema(
                    name=t.tool_name(),
                    description=t.tool_description(),
                    parameters=t.tool_schema(),
                ),
            )
            for t in self._tools.values()
        ]

    async def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> ToolResult:
        tool = self._tools.get(name)
        if not tool:
            return ToolResult.error(f"unknown tool: {name}")
        try:
            return await tool.execute(arguments, context or {})
        except Exception as exc:
            return ToolResult.error(f"tool error: {exc}")

"""File edit tool — string replacement within files.

Mirrors Go's internal/tools/edit.go.
Supports workspace boundary enforcement.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pyclaw.tools.registry import ToolResult


class EditFileTool:
    def __init__(self, workspace: str = ".", restrict_to_workspace: bool = True) -> None:
        self._workspace = workspace
        self._restrict = restrict_to_workspace

    def tool_name(self) -> str:
        return "edit_file"

    def tool_description(self) -> str:
        return "Edit a file by replacing exact text. Use for targeted code/text modifications."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["path", "old_string", "new_string"],
            "properties": {
                "path": {"type": "string", "description": "File path (relative to workspace)"},
                "old_string": {"type": "string", "description": "Exact text to find and replace"},
                "new_string": {"type": "string", "description": "Replacement text"},
                "replace_all": {
                    "type": "boolean",
                    "description": "Replace all occurrences. Default: false (replace first only).",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        workspace = context.get("workspace") or self._workspace
        rel_path = str(arguments.get("path") or "")
        old_str = str(arguments.get("old_string") or "")
        new_str = str(arguments.get("new_string") or "")
        replace_all = bool(arguments.get("replace_all", False))

        if not rel_path:
            return ToolResult.error("path is required")
        if not old_str:
            return ToolResult.error("old_string is required")

        workspace_path = Path(workspace).expanduser().resolve()
        try:
            abs_path = (workspace_path / rel_path).resolve()
        except Exception as exc:
            return ToolResult.error(f"invalid path: {exc}")

        if self._restrict and not str(abs_path).startswith(str(workspace_path)):
            return ToolResult.error("access denied: path is outside workspace")

        try:
            content = abs_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ToolResult.error(f"file not found: {rel_path}")
        except Exception as exc:
            return ToolResult.error(f"read error: {exc}")

        if old_str not in content:
            return ToolResult.error(f"old_string not found in {rel_path}")

        count = content.count(old_str)
        if replace_all:
            new_content = content.replace(old_str, new_str)
            replaced = count
        else:
            new_content = content.replace(old_str, new_str, 1)
            replaced = 1

        try:
            abs_path.write_text(new_content, encoding="utf-8")
        except Exception as exc:
            return ToolResult.error(f"write error: {exc}")

        return ToolResult.ok(f"Replaced {replaced} occurrence(s) in {rel_path}")

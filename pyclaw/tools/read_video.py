"""Read/analyze video tool."""
from __future__ import annotations
import os
from typing import Any

class ReadVideoTool:
    @property
    def name(self) -> str: return "read_video"
    @property
    def description(self) -> str: return "Analyze or describe video content."
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "question": {"type": "string"},
                "workspace": {"type": "string"},
            },
            "required": ["path"],
        }
    async def execute(self, args: dict[str, Any]) -> str:
        path = str(args.get("path", ""))
        workspace = str(args.get("workspace") or "")
        if workspace and not os.path.isabs(path):
            path = os.path.join(workspace, path)
        if not os.path.exists(path):
            return f"Error: file not found: {path}"
        return f"[Video: {os.path.basename(path)} — video analysis not configured]"

__all__ = ["ReadVideoTool"]

"""Read/transcribe audio tool."""
from __future__ import annotations
import os
from typing import Any

class ReadAudioTool:
    @property
    def name(self) -> str: return "read_audio"
    @property  
    def description(self) -> str: return "Transcribe speech from an audio file."
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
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
        # Try Gemini file API if available
        try:
            from pyclaw.tools.gemini_file import upload_file_to_gemini
            result = await upload_file_to_gemini(path, "Transcribe this audio.")
            return result or "[Audio transcription unavailable]"
        except Exception:
            return f"[Audio file: {os.path.basename(path)} — transcription not configured]"

__all__ = ["ReadAudioTool"]

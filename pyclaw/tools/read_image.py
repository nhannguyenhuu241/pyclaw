"""Read image tool — analyze images using vision-capable LLM."""
from __future__ import annotations

import os
from typing import Any, Optional

import httpx


class ReadImageTool:
    """Analyze or describe an image file.

    Uses provider vision capabilities or Gemini File API.
    """

    @property
    def name(self) -> str:
        return "read_image"

    @property
    def description(self) -> str:
        return "Analyze, describe, or answer questions about an image file."

    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to image file or URL",
                },
                "question": {
                    "type": "string",
                    "description": "Question about the image",
                },
                "workspace": {
                    "type": "string",
                    "description": "Workspace root path",
                },
            },
            "required": ["path"],
        }

    async def execute(self, args: dict[str, Any]) -> str:
        path = str(args.get("path", ""))
        question = str(args.get("question") or "Describe this image in detail.")
        workspace = str(args.get("workspace") or "")

        if not path:
            return "Error: path is required"

        # Resolve relative paths against workspace
        if workspace and not path.startswith(("http://", "https://", "/")):
            full_path = os.path.join(workspace, path)
            if os.path.exists(full_path):
                path = full_path

        # Load image content
        image_data = await self._load_image(path)
        if not image_data:
            return f"Error: could not load image from {path}"

        return (
            f"[Image analysis not available in this configuration. "
            f"Image loaded: {os.path.basename(path)}]"
        )

    async def _load_image(self, path: str) -> Optional[bytes]:
        if path.startswith(("http://", "https://")):
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    resp = await client.get(path)
                    if resp.status_code == 200:
                        return resp.content
            except Exception:
                return None
        else:
            try:
                with open(path, "rb") as f:
                    return f.read()
            except OSError:
                return None
        return None

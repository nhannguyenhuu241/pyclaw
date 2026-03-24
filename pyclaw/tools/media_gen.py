"""Media generation tools: create_image, create_audio, create_video.

Mirrors Go's internal/tools/create_image.go, create_audio.go, create_video.go.

All tools save output to workspace and return MEDIA:{abs_path}.
Gracefully returns "provider not configured" if required provider is absent.
"""
from __future__ import annotations

import base64
import uuid
from pathlib import Path
from typing import Any

import httpx

from pyclaw.tools.registry import ToolResult

_MAX_POLL = 30   # seconds to poll for async generation


def _save_bytes(workspace: str, ext: str, data: bytes) -> str:
    """Save bytes to workspace, return absolute path."""
    wp = Path(workspace).expanduser()
    wp.mkdir(parents=True, exist_ok=True)
    filename = f"goclaw_gen_{uuid.uuid4().hex[:12]}.{ext}"
    path = wp / filename
    path.write_bytes(data)
    return str(path)


# ── CreateImageTool ───────────────────────────────────────────────────────────

class CreateImageTool:
    """Generate an image from a text prompt via configured image gen provider."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "create_image"

    def tool_description(self) -> str:
        return "Generate an image from a text description. Returns MEDIA:{path} to the saved image."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Image description"},
                "size": {"type": "string", "description": "Image size, e.g. '1024x1024' (provider-dependent)"},
                "quality": {"type": "string", "enum": ["standard", "hd"], "description": "Generation quality"},
                "style": {"type": "string", "description": "Visual style hint (e.g. 'photorealistic', 'anime')"},
                "n": {"type": "integer", "description": "Number of images (default: 1)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        prompt = str(arguments.get("prompt") or "")
        size = str(arguments.get("size") or "1024x1024")
        quality = str(arguments.get("quality") or "standard")
        style = str(arguments.get("style") or "")
        n = max(1, min(4, int(arguments.get("n") or 1)))
        if not prompt:
            return ToolResult.error("prompt is required")

        workspace = context.get("workspace") or self._workspace

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.tools.media_chain import IMAGE_GEN_PRIORITY, IMAGE_GEN_MODELS, resolve_provider
        provider, model = await resolve_provider(self._pool, self._enc_key, IMAGE_GEN_PRIORITY, IMAGE_GEN_MODELS)
        if not provider:
            return ToolResult.error(
                "No image generation provider configured. "
                "Add an OpenAI, OpenRouter, or DashScope provider with image gen support."
            )

        try:
            api_base = getattr(provider, "_base_url", "https://api.openai.com/v1")
            api_key = getattr(provider, "_api_key", "")

            body: dict[str, Any] = {"model": model, "prompt": prompt, "n": n, "size": size}
            if quality:
                body["quality"] = quality
            if style:
                body["style"] = style

            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(
                    f"{api_base}/images/generations",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=body,
                )
                resp.raise_for_status()
                data = resp.json()

            paths = []
            for item in data.get("data", [])[:n]:
                img_bytes = None
                if item.get("b64_json"):
                    img_bytes = base64.b64decode(item["b64_json"])
                elif item.get("url"):
                    img_url = str(item["url"])
                    # SSRF guard: provider response URLs must not point to internal infrastructure
                    from pyclaw.tools.builtin import _is_private_url
                    if _is_private_url(img_url):
                        continue  # skip SSRF-suspect URLs silently
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        r = await client.get(img_url)
                        r.raise_for_status()
                        img_bytes = r.content
                if img_bytes:
                    path = _save_bytes(workspace, "png", img_bytes)
                    paths.append(f"MEDIA:{path}")

            if not paths:
                return ToolResult.error("No images returned by provider")
            return ToolResult.ok("\n".join(paths))

        except Exception as exc:
            return ToolResult.error(f"image generation failed: {exc}")


# ── CreateAudioTool ───────────────────────────────────────────────────────────

class CreateAudioTool:
    """Generate speech or audio from text/description via TTS/audio gen providers."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "create_audio"

    def tool_description(self) -> str:
        return "Generate speech from text via TTS. Returns MEDIA:{path} to the audio file."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string", "description": "Text to convert to speech"},
                "voice": {"type": "string", "description": "Voice name (provider-specific, e.g. 'alloy', 'nova')"},
                "speed": {"type": "number", "description": "Speech speed multiplier (0.5–2.0, default: 1.0)"},
                "format": {"type": "string", "enum": ["mp3", "opus", "aac", "flac"], "description": "Output format"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        text = str(arguments.get("text") or "")
        voice = str(arguments.get("voice") or "alloy")
        speed = float(arguments.get("speed") or 1.0)
        fmt = str(arguments.get("format") or "mp3")
        if not text:
            return ToolResult.error("text is required")

        workspace = context.get("workspace") or self._workspace

        # Try pyclaw TTS manager first
        try:
            from pyclaw.tts import get_tts_manager
            mgr = get_tts_manager()
            if mgr and mgr.available():
                provider_name = mgr.available()[0]
                audio_bytes = await mgr.synthesize(provider_name, text, voice=voice)
                path = _save_bytes(workspace, fmt, audio_bytes)
                return ToolResult.ok(f"MEDIA:{path}")
        except Exception:
            pass

        # Fallback: OpenAI TTS API directly
        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.providers.factory import ProviderFactory
        factory = ProviderFactory(self._pool, self._enc_key)
        provider = await factory.get("openai")
        if not provider:
            return ToolResult.error(
                "No TTS provider configured. Add an OpenAI provider or configure pyclaw TTS manager."
            )

        try:
            api_base = getattr(provider, "_base_url", "https://api.openai.com/v1")
            api_key = getattr(provider, "_api_key", "")
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(
                    f"{api_base}/audio/speech",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": "tts-1", "input": text, "voice": voice,
                          "speed": speed, "response_format": fmt},
                )
                resp.raise_for_status()
                audio_bytes = resp.content
            path = _save_bytes(workspace, fmt, audio_bytes)
            return ToolResult.ok(f"MEDIA:{path}")
        except Exception as exc:
            return ToolResult.error(f"audio generation failed: {exc}")


# ── CreateVideoTool ───────────────────────────────────────────────────────────

class CreateVideoTool:
    """Generate a short video from text description (MiniMax primary)."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "create_video"

    def tool_description(self) -> str:
        return "Generate a short video from a text description. Returns MEDIA:{path} when complete."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Video description"},
                "duration": {"type": "integer", "description": "Duration in seconds (provider-limited, default: 5)"},
                "aspect_ratio": {"type": "string", "description": "e.g. '16:9', '9:16'"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        prompt = str(arguments.get("prompt") or "")
        if not prompt:
            return ToolResult.error("prompt is required")

        workspace = context.get("workspace") or self._workspace

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        # Only MiniMax supports video generation currently
        from pyclaw.providers.factory import ProviderFactory
        factory = ProviderFactory(self._pool, self._enc_key)
        provider = await factory.get("minimax")
        if not provider:
            return ToolResult.error(
                "Video generation requires MiniMax provider. "
                "Configure a 'minimax' provider with group_id and API key."
            )

        try:
            api_key = getattr(provider, "_api_key", "")
            group_id = getattr(provider, "_group_id", "") or ""
            duration = int(arguments.get("duration") or 5)
            aspect_ratio = str(arguments.get("aspect_ratio") or "16:9")

            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"https://api.minimax.chat/v1/video_generation?GroupId={group_id}",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": "video-01", "prompt": prompt,
                          "duration": duration, "aspect_ratio": aspect_ratio},
                )
                resp.raise_for_status()
                task_id = resp.json().get("task_id", "")

            if not task_id:
                return ToolResult.error("MiniMax did not return a task_id")

            # Poll for completion
            import asyncio
            for _ in range(_MAX_POLL):
                await asyncio.sleep(2)
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.get(
                        f"https://api.minimax.chat/v1/query/video_generation?task_id={task_id}&GroupId={group_id}",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    resp.raise_for_status()
                    result = resp.json()
                    status = result.get("status", "")
                    if status == "Success":
                        video_url = result.get("file_id") or result.get("download_url", "")
                        if video_url.startswith("http"):
                            from pyclaw.tools.builtin import _is_private_url
                            if _is_private_url(video_url):
                                return ToolResult.error("SSRF: provider returned blocked URL")
                            async with httpx.AsyncClient(timeout=120.0) as client:
                                r = await client.get(video_url)
                                r.raise_for_status()
                                path = _save_bytes(workspace, "mp4", r.content)
                                return ToolResult.ok(f"MEDIA:{path}")
                        return ToolResult.ok(f"Video ready (file_id: {video_url})")
                    elif status in ("Failed", "Expired"):
                        return ToolResult.error(f"Video generation failed: {status}")

            return ToolResult.error("Video generation timed out")
        except Exception as exc:
            return ToolResult.error(f"video generation failed: {exc}")

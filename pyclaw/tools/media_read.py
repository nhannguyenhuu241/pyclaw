"""Media reading tools: read_image, read_audio, read_video, read_document.

Mirrors Go's internal/tools/read_image.go, read_audio.go, read_video.go, read_document.go.

Security: file paths are validated against workspace boundary.
External URLs are allowed for image/audio/video (httpx fetch, SSRF protection applied).
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any, Optional

import httpx

from pyclaw.tools.registry import ToolResult

_MAX_FILE_SIZE = 20 * 1024 * 1024   # 20MB

# Reuse the comprehensive SSRF protection from builtin.py
# (covers: loopback, RFC-1918, link-local, IPv4-mapped IPv6,
#  cloud metadata IPs 169.254.169.254, 100.100.100.200, etc.)
from pyclaw.tools.builtin import _is_private_url as _is_blocked_url


def _resolve_path(workspace: str, rel_path: str) -> tuple[Optional[Path], Optional[str]]:
    wp = Path(workspace).expanduser().resolve()
    try:
        abs_path = (wp / rel_path).resolve()
        if not str(abs_path).startswith(str(wp)):
            return None, "path traversal blocked"
        return abs_path, None
    except Exception as exc:
        return None, str(exc)


async def _load_image_bytes(source: str, workspace: str) -> tuple[Optional[bytes], Optional[str], Optional[str]]:
    """Load image from URL or file path. Returns (bytes, mime_type, error)."""
    if source.startswith("http://") or source.startswith("https://"):
        if _is_blocked_url(source):
            return None, None, "SSRF: blocked URL"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(source)
                resp.raise_for_status()
                ct = resp.headers.get("content-type", "image/jpeg").split(";")[0]
                return resp.content, ct, None
        except Exception as exc:
            return None, None, f"fetch failed: {exc}"
    else:
        path, err = _resolve_path(workspace, source)
        if err:
            return None, None, err
        if not path.exists():
            return None, None, f"file not found: {source}"
        if path.stat().st_size > _MAX_FILE_SIZE:
            return None, None, "file too large (>20MB)"
        suffix = path.suffix.lower().lstrip(".")
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                "gif": "image/gif", "webp": "image/webp", "bmp": "image/bmp"}.get(suffix, "image/jpeg")
        return path.read_bytes(), mime, None


# ── ReadImageTool ─────────────────────────────────────────────────────────────

class ReadImageTool:
    """Describe the content of an image using a vision-capable LLM provider."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "read_image"

    def tool_description(self) -> str:
        return "Describe, analyze or extract text from an image. Accepts file path or URL."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string", "description": "Image file path (relative to workspace) or URL"},
                "prompt": {"type": "string", "description": "What to look for or extract. Default: describe the image"},
                "detail": {"type": "string", "enum": ["low", "high", "auto"], "description": "Vision detail level"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        source = str(arguments.get("source") or "")
        prompt = str(arguments.get("prompt") or "Describe this image in detail.")
        if not source:
            return ToolResult.error("source is required")

        workspace = context.get("workspace") or self._workspace
        img_bytes, mime, err = await _load_image_bytes(source, workspace)
        if err:
            return ToolResult.error(err)
        if not img_bytes:
            return ToolResult.error("could not load image")

        # Use vision provider
        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available for provider lookup")

        from pyclaw.tools.media_chain import VISION_PRIORITY, VISION_MODELS, resolve_provider
        provider, model = await resolve_provider(self._pool, self._enc_key, VISION_PRIORITY, VISION_MODELS)
        if not provider:
            # Fallback: just describe from metadata
            return ToolResult.ok(f"[Vision provider not configured. Image loaded: {len(img_bytes)} bytes, type: {mime}]")

        try:
            from pyclaw.providers.types import ChatRequest, Message
            b64 = base64.b64encode(img_bytes).decode()
            msg = Message(
                role="user",
                content=prompt,
                images=[{"type": "base64", "media_type": mime, "data": b64}],
            )
            req = ChatRequest(messages=[msg], model=model, options={"max_tokens": 1024})
            resp = await provider.chat(req)
            return ToolResult.ok(resp.content)
        except Exception as exc:
            return ToolResult.error(f"vision analysis failed: {exc}")


# ── ReadAudioTool ─────────────────────────────────────────────────────────────

class ReadAudioTool:
    """Transcribe audio files using a Whisper-compatible provider."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "read_audio"

    def tool_description(self) -> str:
        return "Transcribe speech from an audio file. Returns transcript text."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string", "description": "Audio file path (mp3, wav, ogg, m4a) or URL"},
                "language": {"type": "string", "description": "Language hint (e.g. 'en', 'vi'). Optional."},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        source = str(arguments.get("source") or "")
        language = str(arguments.get("language") or "")
        if not source:
            return ToolResult.error("source is required")

        workspace = context.get("workspace") or self._workspace

        # Load audio bytes
        if source.startswith("http://") or source.startswith("https://"):
            if _is_blocked_url(source):
                return ToolResult.error("SSRF: blocked URL")
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.get(source)
                    resp.raise_for_status()
                    audio_bytes = resp.content
                    suffix = source.split(".")[-1].lower() or "mp3"
            except Exception as exc:
                return ToolResult.error(f"fetch failed: {exc}")
        else:
            path, err = _resolve_path(workspace, source)
            if err:
                return ToolResult.error(err)
            if not path.exists():
                return ToolResult.error(f"file not found: {source}")
            audio_bytes = path.read_bytes()
            suffix = path.suffix.lower().lstrip(".")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.tools.media_chain import AUDIO_PRIORITY, AUDIO_MODELS, resolve_provider
        provider, model = await resolve_provider(self._pool, self._enc_key, AUDIO_PRIORITY, AUDIO_MODELS)
        if not provider:
            return ToolResult.error("No audio transcription provider configured (need OpenAI or compatible)")

        # Use OpenAI-compat /audio/transcriptions endpoint
        try:
            import io
            api_base = getattr(provider, "_base_url", "https://api.openai.com/v1")
            api_key = getattr(provider, "_api_key", "")
            async with httpx.AsyncClient(timeout=120.0) as client:
                files = {"file": (f"audio.{suffix}", io.BytesIO(audio_bytes), f"audio/{suffix}")}
                data = {"model": model}
                if language:
                    data["language"] = language
                resp = await client.post(
                    f"{api_base}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    files=files, data=data,
                )
                resp.raise_for_status()
                transcript = resp.json().get("text", "")
                return ToolResult.ok(transcript)
        except Exception as exc:
            return ToolResult.error(f"transcription failed: {exc}")


# ── ReadVideoTool ─────────────────────────────────────────────────────────────

class ReadVideoTool:
    """Describe video content using Gemini File API or frame extraction."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "read_video"

    def tool_description(self) -> str:
        return "Describe or analyze video content. Uses Gemini File API for best results."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string", "description": "Video file path or URL"},
                "prompt": {"type": "string", "description": "What to analyze. Default: describe the video"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        source = str(arguments.get("source") or "")
        prompt = str(arguments.get("prompt") or "Describe the content of this video in detail.")
        if not source:
            return ToolResult.error("source is required")

        workspace = context.get("workspace") or self._workspace

        # Try Gemini provider first (best video support)
        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.providers.factory import ProviderFactory
        from pyclaw.providers.gemini import GeminiProvider
        factory = ProviderFactory(self._pool, self._enc_key)
        provider = await factory.get("gemini")

        if not provider or not isinstance(provider, GeminiProvider):
            return ToolResult.error(
                "Video analysis requires Gemini provider. "
                "Configure a 'gemini' provider with a valid API key."
            )

        # Load video file
        if source.startswith("http://") or source.startswith("https://"):
            if _is_blocked_url(source):
                return ToolResult.error("SSRF: blocked URL")
            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    resp = await client.get(source)
                    resp.raise_for_status()
                    video_bytes = resp.content
                    suffix = source.split(".")[-1].lower() or "mp4"
            except Exception as exc:
                return ToolResult.error(f"fetch failed: {exc}")
        else:
            path, err = _resolve_path(workspace, source)
            if err:
                return ToolResult.error(err)
            if not path.exists():
                return ToolResult.error(f"file not found: {source}")
            video_bytes = path.read_bytes()
            suffix = path.suffix.lstrip(".").lower() or "mp4"

        try:
            # Upload to Gemini File API and describe
            api_key = getattr(provider, "_api_key", "")
            import tempfile, os
            with tempfile.NamedTemporaryFile(suffix=f".{suffix}", delete=False) as f:
                f.write(video_bytes)
                tmp_path = f.name
            try:
                from pyclaw.tools.gemini_file import upload_to_gemini, wait_for_gemini_file
                file_uri = await upload_to_gemini(api_key, tmp_path, f"video/{suffix}")
                await wait_for_gemini_file(api_key, file_uri)
            finally:
                os.unlink(tmp_path)

            from pyclaw.providers.types import ChatRequest, Message
            req = ChatRequest(
                messages=[Message(role="user", content=prompt,
                                  images=[{"type": "uri", "uri": file_uri}])],
                model="gemini-2.0-flash",
                options={"max_tokens": 2048},
            )
            resp = await provider.chat(req)
            return ToolResult.ok(resp.content)
        except Exception as exc:
            return ToolResult.error(f"video analysis failed: {exc}")


# ── ReadDocumentTool ──────────────────────────────────────────────────────────

class ReadDocumentTool:
    """Extract text from PDF, DOCX, or other documents."""

    def __init__(self, pool=None, encryption_key: str = "", workspace: str = ".") -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._workspace = workspace

    def tool_name(self) -> str:
        return "read_document"

    def tool_description(self) -> str:
        return "Extract text content from PDF, DOCX, or TXT files. Returns extracted text."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string", "description": "Document file path or URL"},
                "max_chars": {"type": "integer", "description": "Max characters to return (default: 8000)"},
                "page": {"type": "integer", "description": "Specific page number (PDF only, 1-based)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        source = str(arguments.get("source") or "")
        max_chars = int(arguments.get("max_chars") or 8000)
        page = arguments.get("page")
        if not source:
            return ToolResult.error("source is required")

        workspace = context.get("workspace") or self._workspace

        # Load document
        if source.startswith("http://") or source.startswith("https://"):
            if _is_blocked_url(source):
                return ToolResult.error("SSRF: blocked URL")
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.get(source)
                    resp.raise_for_status()
                    doc_bytes = resp.content
                    suffix = source.split("?")[0].split(".")[-1].lower()
            except Exception as exc:
                return ToolResult.error(f"fetch failed: {exc}")
        else:
            path, err = _resolve_path(workspace, source)
            if err:
                return ToolResult.error(err)
            if not path.exists():
                return ToolResult.error(f"file not found: {source}")
            doc_bytes = path.read_bytes()
            suffix = path.suffix.lstrip(".").lower()

        text = ""
        try:
            if suffix in ("txt", "md", "csv", "json", "yaml", "yml", "toml"):
                text = doc_bytes.decode("utf-8", errors="replace")

            elif suffix == "pdf":
                try:
                    import pdfplumber  # type: ignore
                    import io
                    with pdfplumber.open(io.BytesIO(doc_bytes)) as pdf:
                        if page:
                            pages = [pdf.pages[page - 1]] if page <= len(pdf.pages) else []
                        else:
                            pages = pdf.pages
                        text = "\n\n".join(
                            p.extract_text() or f"[Page {p.page_number}: no text]"
                            for p in pages
                        )
                except ImportError:
                    return ToolResult.error("pdfplumber not installed — pip install pdfplumber")

            elif suffix in ("docx",):
                try:
                    import docx  # type: ignore
                    import io
                    doc = docx.Document(io.BytesIO(doc_bytes))
                    text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
                except ImportError:
                    return ToolResult.error("python-docx not installed — pip install python-docx")

            else:
                text = doc_bytes.decode("utf-8", errors="replace")

        except Exception as exc:
            return ToolResult.error(f"document parsing failed: {exc}")

        if not text.strip():
            return ToolResult.ok(f"[Document is empty or has no extractable text: {source}]")

        if len(text) > max_chars:
            text = text[:max_chars] + f"\n\n[... truncated at {max_chars} chars]"

        return ToolResult.ok(text)

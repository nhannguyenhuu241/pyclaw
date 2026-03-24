"""Gemini File API helper — upload + wait for large media files.

Mirrors Go's internal/tools/gemini_file_api.go.
Used by read_video and create_video tools.
"""
from __future__ import annotations

import asyncio
import mimetypes
import os
from pathlib import Path

import httpx

_GEMINI_UPLOAD = "https://generativelanguage.googleapis.com/upload/v1beta/files"
_GEMINI_FILES = "https://generativelanguage.googleapis.com/v1beta/files"


async def upload_to_gemini(api_key: str, file_path: str, mime_type: str = "") -> str:
    """Upload file to Gemini File API. Returns file URI."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"file not found: {file_path}")

    file_size = path.stat().st_size
    if not mime_type:
        mime_type, _ = mimetypes.guess_type(file_path)
        mime_type = mime_type or "application/octet-stream"

    file_bytes = path.read_bytes()

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            _GEMINI_UPLOAD,
            params={"key": api_key},
            headers={
                "X-Goog-Upload-Protocol": "raw",
                "X-Goog-Upload-Command": "start, upload, finalize",
                "X-Goog-Upload-Header-Content-Length": str(file_size),
                "X-Goog-Upload-Header-Content-Type": mime_type,
                "Content-Type": mime_type,
            },
            content=file_bytes,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("file", {}).get("uri", "")


async def wait_for_gemini_file(api_key: str, file_uri: str, timeout: float = 60.0) -> None:
    """Wait for Gemini file to become ACTIVE (max timeout seconds)."""
    # Extract file name from URI: .../files/{name}
    file_name = file_uri.rstrip("/").split("/")[-1]
    deadline = asyncio.get_event_loop().time() + timeout

    async with httpx.AsyncClient(timeout=30.0) as client:
        while asyncio.get_event_loop().time() < deadline:
            resp = await client.get(
                f"{_GEMINI_FILES}/{file_name}",
                params={"key": api_key},
            )
            if resp.status_code == 200:
                state = resp.json().get("state", "")
                if state == "ACTIVE":
                    return
                if state == "FAILED":
                    raise RuntimeError(f"Gemini file processing failed: {file_name}")
            await asyncio.sleep(2.0)

    raise TimeoutError(f"Gemini file {file_name} did not become ACTIVE within {timeout}s")

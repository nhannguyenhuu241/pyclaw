"""Media upload + serve endpoints — /v1/media

Mirrors Go's internal/http/media_upload.go + media_serve.go.
"""
from __future__ import annotations

import mimetypes
import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, File
from fastapi.responses import FileResponse

from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/media", tags=["media"])

_MAX_UPLOAD = 50 * 1024 * 1024  # 50MB

# Allowlist of safe media extensions — blocks .html/.svg/.php/.sh and other
# executable/active-content types that could enable stored XSS or code execution
_ALLOWED_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff", ".avif",  # images
    ".mp3", ".mp4", ".wav", ".ogg", ".m4a", ".aac", ".flac", ".webm",   # audio/video
    ".avi", ".mov", ".mkv", ".ogv",                                        # video
    ".pdf", ".txt", ".md", ".csv",                                         # documents
    ".bin", ".zip",                                                         # generic binary
})


def _media_dir() -> Path:
    cfg = get_config()
    base = Path(cfg.data_dir or "~/.goclaw").expanduser()
    media = base / "media"
    media.mkdir(parents=True, exist_ok=True)
    return media


@router.post("/upload", dependencies=[Depends(authenticate)])
async def upload_media(file: UploadFile = File(...)) -> dict[str, Any]:
    """Upload a media file. Returns URL to access it."""
    content = await file.read()
    if len(content) > _MAX_UPLOAD:
        raise HTTPException(status_code=413, detail={"error": "file too large (max 50MB)"})

    # Determine and validate extension against allowlist
    orig_name = file.filename or "upload"
    suffix = Path(orig_name).suffix.lower() or ".bin"
    if suffix not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={"error": f"file type '{suffix}' not allowed"},
        )
    filename = f"goclaw_media_{uuid.uuid4().hex[:12]}{suffix}"

    media_dir = _media_dir()
    dest = media_dir / filename
    dest.write_bytes(content)

    return {
        "url": f"/v1/media/{filename}",
        "filename": filename,
        "size": len(content),
        "content_type": file.content_type or "application/octet-stream",
    }


@router.get("/{path:path}", dependencies=[Depends(authenticate)])
async def serve_media(path: str) -> Response:
    """Serve a previously uploaded media file."""
    media_dir = _media_dir()
    # Prevent path traversal
    try:
        abs_path = (media_dir / path).resolve()
        if not str(abs_path).startswith(str(media_dir)):
            raise HTTPException(status_code=403, detail={"error": "access denied"})
    except Exception:
        raise HTTPException(status_code=400, detail={"error": "invalid path"})

    if not abs_path.exists() or not abs_path.is_file():
        raise HTTPException(status_code=404, detail={"error": "media not found"})

    mime, _ = mimetypes.guess_type(str(abs_path))
    return Response(
        content=abs_path.read_bytes(),
        media_type=mime or "application/octet-stream",
        headers={"Content-Disposition": f"inline; filename={abs_path.name}"},
    )

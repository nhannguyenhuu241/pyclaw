"""Channel media utilities."""
from __future__ import annotations

import mimetypes
import os

SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
SUPPORTED_AUDIO_TYPES = {"audio/mpeg", "audio/ogg", "audio/wav", "audio/webm"}
SUPPORTED_VIDEO_TYPES = {"video/mp4", "video/webm"}


def detect_media_type(filename: str) -> str:
    """Detect MIME type from filename."""
    mime, _ = mimetypes.guess_type(filename)
    return mime or "application/octet-stream"


def is_image(mime_type: str) -> bool:
    return mime_type in SUPPORTED_IMAGE_TYPES


def is_audio(mime_type: str) -> bool:
    return mime_type in SUPPORTED_AUDIO_TYPES


def is_video(mime_type: str) -> bool:
    return mime_type in SUPPORTED_VIDEO_TYPES


def get_file_size(path: str) -> int:
    """Get file size in bytes."""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0

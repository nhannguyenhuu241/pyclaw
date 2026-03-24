"""Cross-channel media download helpers.

Mirrors Go's internal/channels/media/ + media_utils.go.
"""
from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from typing import Optional

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.attachments")


@dataclass
class MediaAttachment:
    filename: str
    data: bytes
    mime_type: str
    file_id: str = ""


async def download_url(url: str, max_size: int = 20 * 1024 * 1024) -> Optional[bytes]:
    """Download media from a URL with size limit."""
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            content = resp.content
            if len(content) > max_size:
                logger.warning("attachments.too_large", url=url, size=len(content))
                return None
            return content
    except Exception as exc:
        logger.warning("attachments.download_failed", url=url, error=str(exc))
        return None


def guess_mime(filename: str) -> str:
    mime, _ = mimetypes.guess_type(filename)
    return mime or "application/octet-stream"

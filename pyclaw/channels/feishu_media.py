"""Feishu media upload/download helpers.

Mirrors Go's internal/channels/feishu/media.go + media_inbound.go.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from pyclaw.channels.attachments import MediaAttachment
from pyclaw.logging_config import get_logger

if TYPE_CHECKING:
    from pyclaw.channels.feishu_client import FeishuClient

logger = get_logger("pyclaw.channels.feishu_media")


async def download_inbound_media(
    client: "FeishuClient",
    msg_type: str,
    file_key: str,
    message_id: str = "",
) -> Optional[MediaAttachment]:
    """Download inbound media from a Feishu message."""
    try:
        if msg_type == "image":
            data = await client.download_image(file_key)
            if data:
                return MediaAttachment(filename=f"{file_key}.jpg", data=data, mime_type="image/jpeg", file_id=file_key)
        elif msg_type in ("file", "audio", "media"):
            data = await client.download_file(file_key)
            if data:
                return MediaAttachment(filename=file_key, data=data, mime_type="application/octet-stream", file_id=file_key)
    except Exception as exc:
        logger.warning("feishu_media.download_failed", file_key=file_key, error=str(exc))
    return None


async def upload_and_send_image(client: "FeishuClient", chat_id: str, image_bytes: bytes) -> Optional[str]:
    """Upload an image and send it to a chat. Returns message_id."""
    image_key = await client.upload_image(image_bytes)
    if not image_key:
        return None
    resp = await client._post("/im/v1/messages", {
        "receive_id": chat_id,
        "msg_type": "image",
        "content": f'{{"image_key":"{image_key}"}}',
    })
    if resp.get("code") == 0:
        return resp.get("data", {}).get("message_id")
    return None


async def upload_and_send_file(
    client: "FeishuClient",
    chat_id: str,
    file_bytes: bytes,
    filename: str,
) -> Optional[str]:
    """Upload a file and send it to a chat. Returns message_id."""
    import mimetypes
    mime, _ = mimetypes.guess_type(filename)
    file_type = "stream"
    if mime and "audio" in mime:
        file_type = "audio"
    elif mime and "image" in mime:
        file_type = "image"

    file_key = await client.upload_file(file_bytes, filename, file_type)
    if not file_key:
        return None

    resp = await client._post("/im/v1/messages", {
        "receive_id": chat_id,
        "msg_type": "file",
        "content": f'{{"file_key":"{file_key}"}}',
    })
    if resp.get("code") == 0:
        return resp.get("data", {}).get("message_id")
    return None

"""Zalo OA (Official Account) channel — webhook-based.

Phase 25: HMAC webhook verification, message types (text/image/file), refresh token.
Mirrors Go's internal/channels/zalo/ (OA variant).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac as hmac_mod
from typing import Optional

import httpx

from pyclaw.channels.format import ZALO_MAX, chunk_text
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.zalo_oa")

_ZALO_API = "https://openapi.zalo.me/v2.0"
_ZALO_API_V3 = "https://openapi.zalo.me/v3.0"


class ZaloOAChannel(Channel):
    """Zalo Official Account channel."""

    def __init__(self, name: str, oa_access_token: str) -> None:
        self._name = name
        self._access_token = oa_access_token
        self._running = False
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "zalo"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(timeout=30.0)
        self._running = True
        logger.info("zalo_oa.started", channel=self._name)

    async def stop(self) -> None:
        self._running = False
        if self._client:
            await self._client.aclose()
        logger.info("zalo_oa.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def send(self, msg: OutboundMessage) -> None:
        if not self._running or not self._client:
            logger.warning("zalo_oa.not_started", channel=self._name)
            return

        chunks = chunk_text(msg.text, ZALO_MAX)
        for chunk in chunks:
            payload = {
                "recipient": {"user_id": msg.chat_id},
                "message": {"text": chunk},
            }
            headers = {"access_token": self._access_token}
            try:
                resp = await self._client.post(
                    f"{_ZALO_API}/oa/message",
                    json=payload,
                    headers=headers,
                )
                body = resp.json()
                if body.get("error") and body["error"] != 0:
                    logger.warning("zalo_oa.send_failed",
                                   to=msg.chat_id, error=body.get("message"))
            except Exception as exc:
                logger.error("zalo_oa.send_error", to=msg.chat_id, error=str(exc))

    def verify_webhook_signature(self, app_secret: str, mac: str, data: str) -> bool:
        """Verify Zalo OA webhook HMAC signature."""
        expected = hmac_mod.new(app_secret.encode(), data.encode(), hashlib.sha256).hexdigest()
        return hmac_mod.compare_digest(expected, mac)

    def parse_webhook(self, data: dict) -> Optional[InboundMessage]:
        """Parse Zalo OA webhook event — supports text, image, file, sticker."""
        try:
            event_name = data.get("event_name", "")
            info = data.get("sender", {})
            msg = data.get("message", {})
            chat_id = str(info.get("id", ""))
            user_id = chat_id
            username = info.get("display_name", "")
            message_id = msg.get("msg_id", "")
            attachments = []
            text = ""

            if event_name == "user_send_text":
                text = msg.get("text", "")
            elif event_name == "user_send_image":
                text = "[image]"
                url = msg.get("attachment", {}).get("payload", {}).get("url", "")
                if url:
                    attachments.append({"type": "image", "url": url})
            elif event_name == "user_send_file":
                text = "[file]"
                url = msg.get("attachment", {}).get("payload", {}).get("url", "")
                name = msg.get("attachment", {}).get("payload", {}).get("name", "file")
                if url:
                    attachments.append({"type": "file", "url": url, "name": name})
            elif event_name == "user_send_sticker":
                text = "[sticker]"
            else:
                return None  # Unsupported event type

            if not chat_id:
                return None
            return InboundMessage(
                channel=self._name,
                chat_id=chat_id,
                user_id=user_id,
                username=username,
                text=text,
                message_id=message_id,
                attachments=attachments,
            )
        except Exception:
            return None

    async def send_image(self, to_user_id: str, image_url: str, caption: str = "") -> None:
        """Send an image message."""
        if not self._running or not self._client:
            return
        payload = {
            "recipient": {"user_id": to_user_id},
            "message": {
                "attachment": {
                    "type": "template",
                    "payload": {
                        "template_type": "media",
                        "elements": [{"media_type": "image", "url": image_url}],
                    },
                }
            },
        }
        if caption:
            payload["message"]["text"] = caption
        headers = {"access_token": self._access_token}
        try:
            await self._client.post(f"{_ZALO_API}/oa/message", json=payload, headers=headers)
        except Exception as exc:
            logger.error("zalo_oa.send_image_error", to=to_user_id, error=str(exc))

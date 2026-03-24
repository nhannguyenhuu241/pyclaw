"""WhatsApp channel — Meta Cloud API.

Outbound via WhatsApp Cloud API (httpx).
Inbound via webhook events (handled externally, forwarded as InboundMessage).

Mirrors Go's internal/channels/whatsapp/.
"""
from __future__ import annotations

import asyncio
from typing import Optional

import httpx

from pyclaw.channels.format import WHATSAPP_MAX, chunk_text
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.whatsapp")

_WA_API = "https://graph.facebook.com/v20.0"


class WhatsAppChannel(Channel):
    """WhatsApp Cloud API channel."""

    def __init__(self, name: str, phone_number_id: str, access_token: str) -> None:
        self._name = name
        self._phone_number_id = phone_number_id
        self._access_token = access_token
        self._running = False
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "whatsapp"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {self._access_token}"},
            timeout=30.0,
        )
        self._running = True
        logger.info("whatsapp.started", channel=self._name)

    async def stop(self) -> None:
        self._running = False
        if self._client:
            await self._client.aclose()
        logger.info("whatsapp.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def send(self, msg: OutboundMessage) -> None:
        if not self._running or not self._client:
            logger.warning("whatsapp.not_started", channel=self._name)
            return

        chunks = chunk_text(msg.text, WHATSAPP_MAX)
        for chunk in chunks:
            payload = {
                "messaging_product": "whatsapp",
                "to": msg.chat_id,
                "type": "text",
                "text": {"preview_url": False, "body": chunk},
            }
            try:
                url = f"{_WA_API}/{self._phone_number_id}/messages"
                resp = await self._client.post(url, json=payload)
                if resp.status_code not in (200, 201):
                    logger.warning("whatsapp.send_failed",
                                   to=msg.chat_id, status=resp.status_code)
            except Exception as exc:
                logger.error("whatsapp.send_error", to=msg.chat_id, error=str(exc))

    async def send_typing(self, chat_id: str) -> None:
        """Send typing indicator (WhatsApp does not support this via API)."""
        pass  # WhatsApp Cloud API doesn't expose typing indicators

    async def send_media(self, chat_id: str, media_url: str, caption: str = "", media_type: str = "image") -> None:
        """Send a media message (image, audio, video, document)."""
        if not self._running or not self._client:
            return
        payload = {
            "messaging_product": "whatsapp",
            "to": chat_id,
            "type": media_type,
            media_type: {"link": media_url, "caption": caption},
        }
        try:
            url = f"{_WA_API}/{self._phone_number_id}/messages"
            resp = await self._client.post(url, json=payload)
            if resp.status_code not in (200, 201):
                logger.warning("whatsapp.media_failed", to=chat_id, status=resp.status_code)
        except Exception as exc:
            logger.error("whatsapp.media_error", to=chat_id, error=str(exc))

    def parse_webhook(self, data: dict) -> list[InboundMessage]:
        """Parse WhatsApp webhook payload. Returns list (may have multiple messages)."""
        messages = []
        try:
            for entry in data.get("entry", []):
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    for msg in value.get("messages", []):
                        if msg.get("type") != "text":
                            continue
                        contacts = value.get("contacts", [{}])
                        contact = contacts[0] if contacts else {}
                        messages.append(InboundMessage(
                            channel=self._name,
                            chat_id=msg.get("from", ""),
                            user_id=msg.get("from", ""),
                            username=contact.get("profile", {}).get("name", ""),
                            text=msg.get("text", {}).get("body", ""),
                            message_id=msg.get("id", ""),
                        ))
        except Exception:
            pass
        return messages

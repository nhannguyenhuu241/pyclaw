"""Discord channel — webhook-based outbound + interaction events inbound.

Uses Discord Bot API via httpx. Polling via Gateway is complex;
for Wave 4 we implement outbound webhooks + optional inbound via
Discord HTTP interactions (webhook endpoint).

Mirrors Go's internal/channels/discord/.
"""
from __future__ import annotations

import asyncio
from typing import Optional

import httpx

from pyclaw.channels.format import DISCORD_MAX, chunk_text, md_to_discord
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.discord")

_DISCORD_API = "https://discord.com/api/v10"


class DiscordChannel(Channel):
    """Discord channel using Bot token for outbound messages.

    Inbound: Discord sends interactions to a registered webhook URL (handled
    externally via FastAPI endpoint and forwarded as InboundMessage).
    """

    def __init__(self, name: str, token: str) -> None:
        self._name = name
        self._token = token
        self._running = False
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "discord"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(
            headers={"Authorization": f"Bot {self._token}"},
            timeout=30.0,
        )
        self._running = True
        logger.info("discord.started", channel=self._name)

    async def stop(self) -> None:
        self._running = False
        if self._client:
            await self._client.aclose()
        logger.info("discord.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def send(self, msg: OutboundMessage) -> None:
        if not self._running or not self._client:
            logger.warning("discord.not_started", channel=self._name)
            return

        formatted = md_to_discord(msg.text)
        chunks = chunk_text(formatted, DISCORD_MAX)

        for chunk in chunks:
            payload = {"content": chunk}
            if msg.thread_id:
                payload["thread_id"] = msg.thread_id

            try:
                url = f"{_DISCORD_API}/channels/{msg.chat_id}/messages"
                resp = await self._client.post(url, json=payload)
                if resp.status_code not in (200, 201):
                    logger.warning("discord.send_failed",
                                   channel_id=msg.chat_id, status=resp.status_code)
            except Exception as exc:
                logger.error("discord.send_error", channel_id=msg.chat_id, error=str(exc))

    async def send_typing(self, channel_id: str) -> None:
        """Trigger typing indicator in a channel."""
        if not self._running or not self._client:
            return
        try:
            await self._client.post(
                f"{_DISCORD_API}/channels/{channel_id}/typing",
                timeout=5.0,
            )
        except Exception:
            pass

    async def send_embed(self, channel_id: str, embed: dict) -> None:
        """Send a Discord embed message."""
        if not self._running or not self._client:
            return
        try:
            resp = await self._client.post(
                f"{_DISCORD_API}/channels/{channel_id}/messages",
                json={"embeds": [embed]},
            )
            if resp.status_code not in (200, 201):
                logger.warning("discord.embed_failed", channel=channel_id)
        except Exception as exc:
            logger.error("discord.embed_error", channel=channel_id, error=str(exc))

    async def get_profile(self, user_id: str) -> dict:
        """Get Discord user profile."""
        if not self._running or not self._client:
            return {}
        try:
            resp = await self._client.get(f"{_DISCORD_API}/users/{user_id}")
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "id": data.get("id", ""),
                    "name": data.get("global_name") or data.get("username", ""),
                    "username": data.get("username", ""),
                    "avatar": f"https://cdn.discordapp.com/avatars/{data.get('id')}/{data.get('avatar')}.png" if data.get("avatar") else "",
                }
        except Exception:
            pass
        return {}

    def handle_interaction(self, data: dict) -> Optional[InboundMessage]:
        """Parse Discord interaction payload into InboundMessage (call from webhook handler)."""
        try:
            interaction_type = data.get("type", 0)
            if interaction_type != 2:  # APPLICATION_COMMAND
                return None
            user = data.get("member", {}).get("user") or data.get("user", {})
            channel_id = data.get("channel_id", "")
            options = data.get("data", {}).get("options", [])
            text = " ".join(str(o.get("value", "")) for o in options)
            return InboundMessage(
                channel=self._name,
                chat_id=channel_id,
                user_id=str(user.get("id", "")),
                username=user.get("username", ""),
                text=text,
                message_id=data.get("id", ""),
            )
        except Exception:
            return None

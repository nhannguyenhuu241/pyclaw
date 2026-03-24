"""Slack channel — webhook outbound + Events API inbound.

Uses Slack Web API (postMessage) via httpx.
Inbound events delivered to /webhooks/slack endpoint (external handler).

Mirrors Go's internal/channels/slack/.
"""
from __future__ import annotations

import asyncio
from typing import Optional

import httpx

from pyclaw.channels.format import SLACK_MAX, chunk_text, md_to_slack
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.slack")

_SLACK_API = "https://slack.com/api"


class SlackChannel(Channel):
    """Slack channel using Bot OAuth token."""

    def __init__(self, name: str, bot_token: str) -> None:
        self._name = name
        self._token = bot_token
        self._running = False
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "slack"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=30.0,
        )
        self._running = True
        logger.info("slack.started", channel=self._name)

    async def stop(self) -> None:
        self._running = False
        if self._client:
            await self._client.aclose()
        logger.info("slack.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def send(self, msg: OutboundMessage) -> None:
        if not self._running or not self._client:
            logger.warning("slack.not_started", channel=self._name)
            return

        formatted = md_to_slack(msg.text)
        chunks = chunk_text(formatted, SLACK_MAX)

        for chunk in chunks:
            payload: dict = {
                "channel": msg.chat_id,
                "text": chunk,
                "mrkdwn": True,
            }
            if msg.thread_id:
                payload["thread_ts"] = msg.thread_id

            try:
                resp = await self._client.post(
                    f"{_SLACK_API}/chat.postMessage", json=payload,
                )
                body = resp.json()
                if not body.get("ok"):
                    logger.warning("slack.send_failed",
                                   channel=msg.chat_id, error=body.get("error"))
            except Exception as exc:
                logger.error("slack.send_error", channel=msg.chat_id, error=str(exc))

    async def send_typing(self, channel_id: str) -> None:
        """Slack doesn't have typing indicator via API — send ephemeral 'thinking' message."""
        pass  # Slack typing indicators require WebSocket (RTM) — not available via HTTP

    async def send_blocks(self, channel_id: str, blocks: list[dict], text: str = "") -> None:
        """Send a Slack Block Kit message."""
        if not self._running or not self._client:
            return
        payload = {"channel": channel_id, "blocks": blocks, "text": text or ""}
        try:
            resp = await self._client.post(f"{_SLACK_API}/chat.postMessage", json=payload)
            body = resp.json()
            if not body.get("ok"):
                logger.warning("slack.blocks_failed", channel=channel_id, error=body.get("error"))
        except Exception as exc:
            logger.error("slack.blocks_error", channel=channel_id, error=str(exc))

    async def get_profile(self, user_id: str) -> dict:
        """Get Slack user profile via users.info API."""
        if not self._running or not self._client:
            return {}
        try:
            resp = await self._client.get(f"{_SLACK_API}/users.info", params={"user": user_id})
            body = resp.json()
            if body.get("ok"):
                user = body.get("user", {})
                profile = user.get("profile", {})
                return {
                    "id": user.get("id", ""),
                    "name": profile.get("real_name") or user.get("name", ""),
                    "username": user.get("name", ""),
                    "avatar": profile.get("image_48", ""),
                }
        except Exception:
            pass
        return {}

    async def update_message(self, channel_id: str, ts: str, text: str) -> bool:
        """Edit an existing message (for streaming responses)."""
        if not self._running or not self._client:
            return False
        try:
            resp = await self._client.post(
                f"{_SLACK_API}/chat.update",
                json={"channel": channel_id, "ts": ts, "text": md_to_slack(text), "mrkdwn": True},
            )
            return resp.json().get("ok", False)
        except Exception as exc:
            logger.error("slack.update_error", error=str(exc))
            return False

    async def delete_message(self, channel_id: str, ts: str) -> bool:
        """Delete a message."""
        if not self._running or not self._client:
            return False
        try:
            resp = await self._client.post(
                f"{_SLACK_API}/chat.delete",
                json={"channel": channel_id, "ts": ts},
            )
            return resp.json().get("ok", False)
        except Exception as exc:
            logger.error("slack.delete_error", error=str(exc))
            return False

    async def add_reaction(self, channel_id: str, ts: str, emoji: str) -> bool:
        """Add an emoji reaction to a message."""
        if not self._running or not self._client:
            return False
        try:
            resp = await self._client.post(
                f"{_SLACK_API}/reactions.add",
                json={"channel": channel_id, "timestamp": ts, "name": emoji.strip(":")},
            )
            return resp.json().get("ok", False)
        except Exception:
            return False

    async def upload_file(
        self,
        channel_id: str,
        file_bytes: bytes,
        filename: str,
        title: str = "",
        thread_ts: str = "",
    ) -> Optional[str]:
        """Upload a file to a Slack channel. Returns file URL."""
        if not self._running or not self._client:
            return None
        import io
        files = {"file": (filename, io.BytesIO(file_bytes), "application/octet-stream")}
        data: dict = {"channels": channel_id, "filename": filename}
        if title:
            data["title"] = title
        if thread_ts:
            data["thread_ts"] = thread_ts
        try:
            resp = await self._client.post(
                f"{_SLACK_API}/files.upload",
                files=files, data=data,
            )
            body = resp.json()
            if body.get("ok"):
                return body.get("file", {}).get("permalink", "")
        except Exception as exc:
            logger.error("slack.upload_error", error=str(exc))
        return None

    async def list_channels(self, limit: int = 200) -> list[dict]:
        """List public channels in the workspace."""
        if not self._running or not self._client:
            return []
        try:
            resp = await self._client.get(
                f"{_SLACK_API}/conversations.list",
                params={"limit": limit, "types": "public_channel,private_channel"},
            )
            body = resp.json()
            if body.get("ok"):
                return [{"id": c.get("id"), "name": c.get("name")} for c in body.get("channels", [])]
        except Exception:
            pass
        return []

    async def get_thread_messages(self, channel_id: str, thread_ts: str, limit: int = 20) -> list[dict]:
        """Get messages in a thread."""
        if not self._running or not self._client:
            return []
        try:
            resp = await self._client.get(
                f"{_SLACK_API}/conversations.replies",
                params={"channel": channel_id, "ts": thread_ts, "limit": limit},
            )
            body = resp.json()
            if body.get("ok"):
                return body.get("messages", [])
        except Exception:
            pass
        return []

    def parse_event(self, data: dict) -> Optional[InboundMessage]:
        """Parse Slack Events API payload into InboundMessage."""
        try:
            event = data.get("event", {})
            if event.get("type") != "message":
                return None
            if event.get("subtype"):  # bot messages, edits, etc.
                return None
            return InboundMessage(
                channel=self._name,
                chat_id=event.get("channel", ""),
                user_id=event.get("user", ""),
                username=event.get("username", ""),
                text=event.get("text", ""),
                message_id=event.get("ts", ""),
                thread_id=event.get("thread_ts", ""),
            )
        except Exception:
            return None

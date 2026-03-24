"""Feishu/Lark channel — full implementation.

Phase 20: Expanded with FeishuClient, card builder, parse, WS transport.
Mirrors Go's internal/channels/feishu/ (13 files).
"""
from __future__ import annotations

import asyncio
from typing import Optional

import httpx

from pyclaw.channels.format import FEISHU_MAX, chunk_text, md_to_feishu
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.feishu")

_FEISHU_API = "https://open.feishu.cn/open-apis"


class FeishuChannel(Channel):
    """Feishu/Lark channel — full implementation with cards, media, WS transport."""

    def __init__(
        self,
        name: str,
        app_id: str,
        app_secret: str,
        use_ws: bool = False,
    ) -> None:
        self._name = name
        self._app_id = app_id
        self._app_secret = app_secret
        self._use_ws = use_ws
        self._running = False
        self._token: Optional[str] = None
        self._client: Optional[httpx.AsyncClient] = None
        self._token_task: Optional[asyncio.Task] = None
        # Phase 20: enhanced components
        self._feishu_client = None
        self._ws_transport = None
        # Track active streaming messages: message_id → text buffer
        self._streaming: dict[str, str] = {}

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "feishu"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(timeout=30.0)
        await self._refresh_token()
        self._token_task = asyncio.create_task(
            self._token_refresh_loop(), name=f"feishu-token-{self._name}"
        )
        self._running = True
        # Phase 20: start enhanced client + optional WS
        from pyclaw.channels.feishu_client import FeishuClient
        self._feishu_client = FeishuClient(self._app_id, self._app_secret)
        await self._feishu_client.start()
        if self._use_ws:
            from pyclaw.channels.feishu_ws import LarkWSTransport
            self._ws_transport = LarkWSTransport(
                self._app_id, self._app_secret,
                on_event=self._on_ws_event,
            )
            self._ws_transport.start()
        logger.info("feishu.started", channel=self._name)

    def _on_ws_event(self, event: dict) -> None:
        """Handle WS-received events from Lark."""
        from pyclaw.channels.feishu_parse import parse_event
        inbound = parse_event(self._name, event)
        if inbound:
            asyncio.ensure_future(self._handle_inbound(inbound))

    async def stop(self) -> None:
        self._running = False
        if self._ws_transport:
            await self._ws_transport.stop()
        if self._feishu_client:
            await self._feishu_client.stop()
        if self._token_task and not self._token_task.done():
            self._token_task.cancel()
            try:
                await self._token_task
            except asyncio.CancelledError:
                pass
        if self._client:
            await self._client.aclose()
        logger.info("feishu.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def _refresh_token(self) -> None:
        if not self._client:
            return
        try:
            resp = await self._client.post(
                f"{_FEISHU_API}/auth/v3/tenant_access_token/internal",
                json={"app_id": self._app_id, "app_secret": self._app_secret},
            )
            data = resp.json()
            if data.get("code") == 0:
                self._token = data["tenant_access_token"]
        except Exception as exc:
            logger.warning("feishu.token_refresh_failed", error=str(exc))

    async def _token_refresh_loop(self) -> None:
        # Feishu tokens expire in ~2 hours; refresh every 100 min
        while self._running:
            await asyncio.sleep(6000)
            await self._refresh_token()

    async def send(self, msg: OutboundMessage) -> None:
        import json as _json
        if not self._client or not self._token:
            logger.warning("feishu.not_ready", channel=self._name)
            return

        text = md_to_feishu(msg.text)
        chunks = chunk_text(text, FEISHU_MAX)

        for chunk in chunks:
            payload = {
                "receive_id": msg.chat_id,
                "msg_type": "text",
                "content": _json.dumps({"text": chunk}),
            }
            headers = {"Authorization": f"Bearer {self._token}"}
            try:
                resp = await self._client.post(
                    f"{_FEISHU_API}/im/v1/messages?receive_id_type=chat_id",
                    json=payload,
                    headers=headers,
                )
                body = resp.json()
                if body.get("code") != 0:
                    logger.warning("feishu.send_failed",
                                   chat=msg.chat_id, code=body.get("code"))
            except Exception as exc:
                logger.error("feishu.send_error", chat=msg.chat_id, error=str(exc))

    async def send_card(self, chat_id: str, card: dict) -> Optional[str]:
        """Send an interactive card message. Returns message_id."""
        if self._feishu_client:
            return await self._feishu_client.send_card(chat_id, card)
        return None

    async def update_message(self, message_id: str, text: str) -> bool:
        """Update/edit an existing message (for streaming LLM responses)."""
        if not self._feishu_client:
            return False
        import json as _json
        content = _json.dumps({"text": md_to_feishu(text)})
        return await self._feishu_client.update_message(message_id, content, "text")

    async def stream_update(self, chat_id: str, text_chunk: str) -> None:
        """Accumulate and stream-update a message with progressive content."""
        if not self._feishu_client:
            return
        key = f"stream:{chat_id}"
        self._streaming[key] = self._streaming.get(key, "") + text_chunk
        # Send/update message
        if key not in self._streaming or not self._streaming.get(f"{key}:msg_id"):
            msg_id = await self._feishu_client.send_text(chat_id, self._streaming[key])
            if msg_id:
                self._streaming[f"{key}:msg_id"] = msg_id
        else:
            msg_id = self._streaming[f"{key}:msg_id"]
            import json as _j
            await self._feishu_client.update_message(
                msg_id, _j.dumps({"text": self._streaming[key]}), "text"
            )

    async def list_group_members(self, chat_id: str) -> list[dict]:
        """List members of a Feishu group chat."""
        if self._feishu_client:
            return await self._feishu_client.list_chat_members(chat_id)
        return []

    async def get_profile(self, user_id: str) -> dict:
        """Get Feishu user profile."""
        if self._feishu_client:
            return await self._feishu_client.get_user_info(user_id)
        return {}

    def parse_event(self, data: dict) -> Optional[InboundMessage]:
        """Parse Feishu event payload using enhanced parser."""
        from pyclaw.channels.feishu_parse import parse_event as _parse, handle_challenge
        # Handle URL verification challenge
        challenge = handle_challenge(data)
        if challenge:
            return None  # Caller must respond with challenge
        return _parse(self._name, data)

"""Zalo Personal channel — WebSocket bridge.

Zalo Personal does not have an official API; this implements a WebSocket
bridge client that connects to a local/remote bridge service which proxies
Zalo Personal messages (similar to the Go implementation's bridge).

If the bridge URL is not configured, the channel starts in degraded mode
(outbound only via bridge REST endpoint if available).

Mirrors Go's internal/channels/zalo/ (personal variant).
"""
from __future__ import annotations

import asyncio
import json
from typing import Optional

import httpx

from pyclaw.channels.format import ZALO_MAX, chunk_text
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.zalo_personal")


class ZaloPersonalChannel(Channel):
    """Zalo Personal via bridge WebSocket."""

    def __init__(self, name: str, bridge_url: str, phone: str = "") -> None:
        """
        Args:
            bridge_url: WebSocket URL of the Zalo bridge (e.g. ws://localhost:8765)
            phone: Zalo phone number (for identification/logging)
        """
        self._name = name
        self._bridge_url = bridge_url
        self._phone = phone
        self._running = False
        self._ws_task: Optional[asyncio.Task] = None
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "zalo_personal"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(timeout=30.0)
        self._running = True
        if self._bridge_url.startswith("ws"):
            self._ws_task = asyncio.create_task(
                self._ws_loop(), name=f"zalo-personal-ws-{self._name}"
            )
        logger.info("zalo_personal.started", channel=self._name, bridge=self._bridge_url)

    async def stop(self) -> None:
        self._running = False
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass
        if self._client:
            await self._client.aclose()
        logger.info("zalo_personal.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    async def _ws_loop(self) -> None:
        """Connect to bridge WebSocket with exponential backoff reconnect."""
        try:
            import websockets  # type: ignore
        except ImportError:
            logger.warning("zalo_personal.websockets_missing",
                           hint="pip install websockets")
            return

        backoff = 1.0
        while self._running:
            try:
                async with websockets.connect(
                    self._bridge_url,
                    ping_interval=30,
                    ping_timeout=10,
                ) as ws:
                    logger.info("zalo_personal.bridge_connected", channel=self._name)
                    backoff = 1.0  # reset on successful connection
                    async for raw in ws:
                        try:
                            data = json.loads(raw)
                            msg = self._parse_bridge_message(data)
                            if msg:
                                await self._handle_inbound(msg)
                        except Exception:
                            pass
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("zalo_personal.bridge_disconnected",
                               channel=self._name, error=str(exc), retry_in=backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60.0)  # exponential backoff, max 60s

    def _parse_bridge_message(self, data: dict) -> Optional[InboundMessage]:
        try:
            if data.get("type") != "message":
                return None
            return InboundMessage(
                channel=self._name,
                chat_id=str(data.get("fromId", "")),
                user_id=str(data.get("fromId", "")),
                username=data.get("fromName", ""),
                text=data.get("content", ""),
                message_id=str(data.get("msgId", "")),
            )
        except Exception:
            return None

    async def send(self, msg: OutboundMessage) -> None:
        """Send via bridge REST endpoint (HTTP POST to bridge)."""
        if not self._bridge_url or not self._client:
            logger.warning("zalo_personal.send_no_bridge", channel=self._name)
            return

        # Convert ws:// bridge URL to http:// for REST sends
        http_url = self._bridge_url.replace("ws://", "http://").replace("wss://", "https://")
        if not http_url.startswith("http"):
            http_url = f"http://{http_url}"

        chunks = chunk_text(msg.text, ZALO_MAX)
        for chunk in chunks:
            try:
                await self._client.post(
                    f"{http_url}/send",
                    json={"to": msg.chat_id, "message": chunk},
                    timeout=15.0,
                )
            except Exception as exc:
                logger.error("zalo_personal.send_error", to=msg.chat_id, error=str(exc))

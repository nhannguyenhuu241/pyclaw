"""Feishu Lark WebSocket transport.

Mirrors Go's internal/channels/feishu/larkws.go + larkws_proto.go.

Lark WS is a proprietary protocol:
1. Connect to wss://connect.feishu.cn/connect/push (get endpoint from API first)
2. Send register frame with app credentials
3. Receive event frames as JSON
4. Reply with pong frames to heartbeat pings

Frame structure:
  {"type": "pong"/"ping"/"register"/"event", "headers": {...}, "payload": "...base64..."}
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Any, Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.feishu_ws")

_WS_ENDPOINT_API = "https://open.feishu.cn/open-apis/push/service/apps/connect_v2"
_RECONNECT_BASE = 1.0
_RECONNECT_MAX = 60.0
_HEARTBEAT_INTERVAL = 30.0

# Frame type constants
FRAME_TYPE_PONG = "pong"
FRAME_TYPE_PING = "ping"
FRAME_TYPE_REGISTER = "register"
FRAME_TYPE_EVENT = "event"


class LarkWSTransport:
    """Lark WebSocket event transport — alternative to HTTP webhooks."""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        on_event: Optional[Callable[[dict], None]] = None,
    ) -> None:
        self._app_id = app_id
        self._app_secret = app_secret
        self._on_event = on_event
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._ws = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._connect_loop(), name="feishu-ws")
        logger.info("feishu_ws.started")

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _connect_loop(self) -> None:
        """Reconnect loop with exponential backoff."""
        backoff = _RECONNECT_BASE
        while self._running:
            try:
                await self._connect()
                backoff = _RECONNECT_BASE  # reset on success
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("feishu_ws.disconnected", error=str(exc), retry_in=backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, _RECONNECT_MAX)

    async def _connect(self) -> None:
        """Connect and process events until disconnect."""
        try:
            import websockets  # type: ignore
        except ImportError:
            raise RuntimeError("websockets not installed — pip install websockets")

        # Get WS endpoint URL from Feishu API
        ws_url = await self._get_ws_endpoint()
        if not ws_url:
            raise RuntimeError("Could not get Feishu WS endpoint")

        logger.info("feishu_ws.connecting", url=ws_url[:50] + "...")
        async with websockets.connect(ws_url) as ws:
            self._ws = ws
            # Register with app credentials
            await self._send_frame(ws, FRAME_TYPE_REGISTER, {
                "app_id": self._app_id,
                "app_secret": self._app_secret,
            })

            # Process frames + heartbeat
            heartbeat_task = asyncio.create_task(self._heartbeat_loop(ws))
            try:
                async for raw in ws:
                    if not self._running:
                        break
                    try:
                        frame = json.loads(raw)
                        await self._handle_frame(frame)
                    except Exception as exc:
                        logger.warning("feishu_ws.frame_error", error=str(exc))
            finally:
                heartbeat_task.cancel()
                self._ws = None

    async def _get_ws_endpoint(self) -> Optional[str]:
        """Get Lark WS endpoint URL from REST API."""
        import httpx
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                    json={"app_id": self._app_id, "app_secret": self._app_secret},
                )
                token_data = resp.json()
                token = token_data.get("tenant_access_token", "")
                if not token:
                    return None
                resp2 = await client.post(
                    _WS_ENDPOINT_API,
                    headers={"Authorization": f"Bearer {token}"},
                    json={},
                )
                data = resp2.json()
                return data.get("data", {}).get("url")
        except Exception as exc:
            logger.warning("feishu_ws.endpoint_failed", error=str(exc))
            return None

    async def _send_frame(self, ws, frame_type: str, payload: Any = None) -> None:
        payload_str = json.dumps(payload) if payload else ""
        payload_b64 = base64.b64encode(payload_str.encode()).decode() if payload_str else ""
        frame = json.dumps({
            "type": frame_type,
            "headers": {"time": str(int(time.time() * 1000))},
            "payload": payload_b64,
        })
        await ws.send(frame)

    _MAX_FRAME_SIZE = 1_000_000  # 1MB max payload

    async def _handle_frame(self, frame: dict) -> None:
        frame_type = frame.get("type", "")
        if frame_type == FRAME_TYPE_PING:
            if self._ws:
                await self._send_frame(self._ws, FRAME_TYPE_PONG)
            return
        if frame_type == FRAME_TYPE_EVENT:
            payload_b64 = frame.get("payload", "")
            if payload_b64:
                # C-5: Guard against oversized payloads (OOM prevention)
                if len(payload_b64) > self._MAX_FRAME_SIZE:
                    logger.warning("feishu_ws.payload_too_large", size=len(payload_b64))
                    return
                try:
                    payload_str = base64.b64decode(payload_b64).decode()
                    event = json.loads(payload_str)
                    if self._on_event:
                        self._on_event(event)
                except Exception as exc:
                    logger.warning("feishu_ws.event_parse_failed", error=str(exc))

    async def _heartbeat_loop(self, ws) -> None:
        """Send periodic ping frames."""
        while self._running:
            await asyncio.sleep(_HEARTBEAT_INTERVAL)
            try:
                await self._send_frame(ws, FRAME_TYPE_PING)
            except Exception:
                break

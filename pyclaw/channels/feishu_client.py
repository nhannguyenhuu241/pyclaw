"""Feishu/Lark API client — HTTP client with token management and all API endpoints.

Mirrors Go's internal/channels/feishu/larkclient.go + larkclient_messaging.go.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Optional

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.feishu_client")

_BASE = "https://open.feishu.cn/open-apis"
_TOKEN_TTL = 7000  # seconds (Feishu tokens expire in ~2h, refresh at ~1.9h)
# Feishu rate limit: ~50 messages/second per app
_RATE_SEMAPHORE_SIZE = 5


class FeishuClient:
    """Low-level Feishu API client with auto-refreshing tenant token."""

    def __init__(self, app_id: str, app_secret: str) -> None:
        self._app_id = app_id
        self._app_secret = app_secret
        self._token: Optional[str] = None
        self._token_expires: float = 0.0
        self._client: Optional[httpx.AsyncClient] = None
        self._sem = asyncio.Semaphore(_RATE_SEMAPHORE_SIZE)
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self._client = httpx.AsyncClient(timeout=30.0)
        await self._refresh_token()

    async def stop(self) -> None:
        if self._client:
            await self._client.aclose()

    # ── Token management ──────────────────────────────────────────────────────

    async def _refresh_token(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{_BASE}/auth/v3/tenant_access_token/internal",
                    json={"app_id": self._app_id, "app_secret": self._app_secret},
                )
                data = resp.json()
                if data.get("code") == 0:
                    self._token = data["tenant_access_token"]
                    self._token_expires = time.time() + _TOKEN_TTL
        except Exception as exc:
            logger.warning("feishu.token_refresh_failed", error=str(exc))

    async def _ensure_token(self) -> str:
        if not self._token or time.time() > self._token_expires:
            async with self._lock:
                if not self._token or time.time() > self._token_expires:
                    await self._refresh_token()
        return self._token or ""

    def _auth_headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    async def _get(self, path: str, params: Optional[dict] = None) -> dict:
        token = await self._ensure_token()
        async with self._sem:
            resp = await self._client.get(
                f"{_BASE}{path}", params=params, headers=self._auth_headers(token),
            )
            return resp.json()

    async def _post(self, path: str, body: dict) -> dict:
        token = await self._ensure_token()
        async with self._sem:
            resp = await self._client.post(
                f"{_BASE}{path}", json=body, headers=self._auth_headers(token),
            )
            return resp.json()

    async def _patch(self, path: str, body: dict) -> dict:
        token = await self._ensure_token()
        async with self._sem:
            resp = await self._client.patch(
                f"{_BASE}{path}", json=body, headers=self._auth_headers(token),
            )
            return resp.json()

    # ── Messaging API ─────────────────────────────────────────────────────────

    async def send_text(self, chat_id: str, text: str) -> Optional[str]:
        """Send a plain text message. Returns message_id or None."""
        resp = await self._post("/im/v1/messages", {
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        })
        if resp.get("code") == 0:
            return resp.get("data", {}).get("message_id")
        logger.warning("feishu.send_text_failed", chat=chat_id, code=resp.get("code"))
        return None

    async def send_rich_text(self, chat_id: str, title: str, content: list) -> Optional[str]:
        """Send a rich text (post) message with formatted content."""
        resp = await self._post("/im/v1/messages", {
            "receive_id": chat_id,
            "msg_type": "post",
            "content": json.dumps({
                "post": {"zh_cn": {"title": title, "content": content}}
            }),
        })
        if resp.get("code") == 0:
            return resp.get("data", {}).get("message_id")
        return None

    async def send_card(self, chat_id: str, card: dict) -> Optional[str]:
        """Send an interactive card message."""
        resp = await self._post("/im/v1/messages", {
            "receive_id": chat_id,
            "msg_type": "interactive",
            "content": json.dumps(card),
        })
        if resp.get("code") == 0:
            return resp.get("data", {}).get("message_id")
        logger.warning("feishu.send_card_failed", code=resp.get("code"), msg=resp.get("msg"))
        return None

    async def update_message(self, message_id: str, content: str, msg_type: str = "text") -> bool:
        """Edit an existing message (for streaming updates)."""
        resp = await self._patch(f"/im/v1/messages/{message_id}", {
            "msg_type": msg_type,
            "content": content,
        })
        return resp.get("code") == 0

    async def reply_message(self, message_id: str, text: str) -> Optional[str]:
        """Reply to a specific message."""
        resp = await self._post(f"/im/v1/messages/{message_id}/reply", {
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        })
        if resp.get("code") == 0:
            return resp.get("data", {}).get("message_id")
        return None

    async def get_message(self, message_id: str) -> Optional[dict]:
        resp = await self._get(f"/im/v1/messages/{message_id}")
        if resp.get("code") == 0:
            items = resp.get("data", {}).get("items", [])
            return items[0] if items else None
        return None

    # ── Group/chat management ─────────────────────────────────────────────────

    async def list_chat_members(self, chat_id: str) -> list[dict]:
        """List members of a group chat."""
        resp = await self._get(f"/im/v1/chats/{chat_id}/members")
        if resp.get("code") == 0:
            members = resp.get("data", {}).get("items", [])
            return [{"id": m.get("member_id"), "name": m.get("name", "")} for m in members]
        return []

    async def get_user_info(self, user_id: str) -> dict:
        resp = await self._get(f"/contact/v3/users/{user_id}")
        if resp.get("code") == 0:
            user = resp.get("data", {}).get("user", {})
            return {"id": user_id, "name": user.get("name", ""), "avatar": user.get("avatar", {}).get("avatar_72", "")}
        return {}

    # ── File/media API ────────────────────────────────────────────────────────

    async def upload_image(self, image_bytes: bytes) -> Optional[str]:
        """Upload image, return image_key."""
        token = await self._ensure_token()
        import io
        files = {"image": ("image.jpg", io.BytesIO(image_bytes), "image/jpeg")}
        data = {"image_type": "message"}
        headers = {"Authorization": f"Bearer {token}"}
        async with self._sem:
            resp = await self._client.post(
                f"{_BASE}/im/v1/images", files=files, data=data, headers=headers,
            )
            result = resp.json()
        if result.get("code") == 0:
            return result.get("data", {}).get("image_key")
        return None

    async def upload_file(self, file_bytes: bytes, filename: str, file_type: str = "stream") -> Optional[str]:
        """Upload file, return file_key."""
        token = await self._ensure_token()
        import io
        files = {"file": (filename, io.BytesIO(file_bytes), "application/octet-stream")}
        data = {"file_type": file_type, "file_name": filename}
        headers = {"Authorization": f"Bearer {token}"}
        async with self._sem:
            resp = await self._client.post(
                f"{_BASE}/im/v1/files", files=files, data=data, headers=headers,
            )
            result = resp.json()
        if result.get("code") == 0:
            return result.get("data", {}).get("file_key")
        return None

    async def download_file(self, file_key: str) -> Optional[bytes]:
        """Download a file by file_key."""
        token = await self._ensure_token()
        async with self._sem:
            resp = await self._client.get(
                f"{_BASE}/im/v1/files/{file_key}",
                headers={"Authorization": f"Bearer {token}"},
            )
        if resp.status_code == 200:
            return resp.content
        return None

    async def download_image(self, image_key: str) -> Optional[bytes]:
        """Download an image by image_key."""
        token = await self._ensure_token()
        async with self._sem:
            resp = await self._client.get(
                f"{_BASE}/im/v1/images/{image_key}",
                headers={"Authorization": f"Bearer {token}"},
            )
        if resp.status_code == 200:
            return resp.content
        return None

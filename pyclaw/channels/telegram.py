"""Telegram channel — polling-based implementation using httpx.

No external library dependency — uses Telegram Bot API directly via httpx.
Mirrors Go's internal/channels/telegram/ implementation.
"""
from __future__ import annotations

import asyncio
from typing import Any, Optional

import httpx

from pyclaw.channels.format import TELEGRAM_MAX, chunk_text, md_to_telegram
from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.telegram")

_BASE = "https://api.telegram.org/bot{token}"


class TelegramChannel(Channel):
    """Telegram Bot API channel (long-polling + send)."""

    def __init__(self, name: str, token: str, parse_mode: str = "HTML") -> None:
        self._name = name
        self._token = token
        self._parse_mode = parse_mode
        self._base = f"https://api.telegram.org/bot{token}"
        self._running = False
        self._poll_task: Optional[asyncio.Task] = None
        self._offset = 0
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "telegram"

    async def start(self) -> None:
        if self._running:
            return
        self._client = httpx.AsyncClient(timeout=35.0)
        self._running = True
        self._poll_task = asyncio.create_task(self._poll_loop(), name=f"telegram-poll-{self._name}")
        logger.info("telegram.started", channel=self._name)

    async def stop(self) -> None:
        self._running = False
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        if self._client:
            await self._client.aclose()
        logger.info("telegram.stopped", channel=self._name)

    def is_running(self) -> bool:
        return self._running

    # ── Polling ──────────────────────────────────────────────────────────────

    async def _poll_loop(self) -> None:
        while self._running:
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("telegram.poll_error", channel=self._name, error=str(exc))
                await asyncio.sleep(5)

    async def _poll_once(self) -> None:
        if not self._client:
            return
        try:
            resp = await self._client.post(
                f"{self._base}/getUpdates",
                json={
                    "offset": self._offset,
                    "timeout": 25,
                    "allowed_updates": ["message", "callback_query", "edited_message"],
                },
                timeout=30.0,
            )
            data = resp.json()
        except Exception as exc:
            logger.warning("telegram.get_updates_failed", error=str(exc))
            await asyncio.sleep(3)
            return

        if not data.get("ok"):
            return

        for update in data.get("result", []):
            self._offset = update["update_id"] + 1
            await self._handle_update(update)

    async def _handle_update(self, update: dict) -> None:
        # Handle callback queries (inline keyboard button presses)
        if update.get("callback_query"):
            await self._handle_callback(update["callback_query"])
            return

        msg = update.get("message") or update.get("edited_message")
        if not msg:
            return

        chat = msg.get("chat", {})
        sender = msg.get("from", {})
        username = sender.get("username") or sender.get("first_name", "")
        chat_id = str(chat.get("id", ""))
        user_id = str(sender.get("id", ""))
        message_id = str(msg.get("message_id", ""))

        # Handle voice messages (download + transcribe)
        if msg.get("voice") and self._client:
            voice = msg["voice"]
            file_id = voice.get("file_id", "")
            if file_id:
                audio_bytes = await self._download_file(file_id)
                if audio_bytes:
                    inbound = InboundMessage(
                        channel=self._name, chat_id=chat_id, user_id=user_id,
                        username=username, text="[voice message]",
                        message_id=message_id,
                        attachments=[{"type": "audio", "data": audio_bytes, "mime": "audio/ogg"}],
                    )
                    await self._handle_inbound(inbound)
                return

        # Handle photos
        if msg.get("photo") and self._client:
            photos = msg["photo"]
            if photos:
                largest = max(photos, key=lambda p: p.get("file_size", 0))
                file_id = largest.get("file_id", "")
                caption = msg.get("caption", "") or ""
                if file_id:
                    img_bytes = await self._download_file(file_id)
                    inbound = InboundMessage(
                        channel=self._name, chat_id=chat_id, user_id=user_id,
                        username=username, text=caption or "[photo]",
                        message_id=message_id,
                        attachments=[{"type": "image", "data": img_bytes or b"", "mime": "image/jpeg"}],
                    )
                    await self._handle_inbound(inbound)
                    return

        text = msg.get("text", "")
        if not text:
            return

        # Handle commands
        if text.startswith("/"):
            await self._handle_command(text, chat_id, user_id, username, message_id)
            return

        inbound = InboundMessage(
            channel=self._name,
            chat_id=chat_id,
            user_id=user_id,
            username=username,
            text=text,
            message_id=message_id,
        )
        await self._handle_inbound(inbound)

    async def _handle_command(
        self, text: str, chat_id: str, user_id: str, username: str, message_id: str
    ) -> None:
        """Dispatch /command messages to built-in handlers or forward as inbound."""
        parts = text.split()
        cmd = parts[0].lstrip("/").split("@")[0].lower()
        args = " ".join(parts[1:]) if len(parts) > 1 else ""

        if cmd == "start":
            await self.send(OutboundMessage(
                channel=self._name, chat_id=chat_id,
                text=f"👋 Hello {username}! I'm ready to help. Send me a message.",
            ))
            return
        if cmd == "help":
            await self.send(OutboundMessage(
                channel=self._name, chat_id=chat_id,
                text="**Commands:**\n/start — Welcome\n/help — This message\n/pair — Pair a new device",
            ))
            return

        # Forward all other commands as regular messages
        inbound = InboundMessage(
            channel=self._name, chat_id=chat_id, user_id=user_id,
            username=username, text=text, message_id=message_id,
        )
        await self._handle_inbound(inbound)

    async def _handle_callback(self, callback: dict) -> None:
        """Handle inline keyboard button callbacks."""
        msg = callback.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        user_id = str(callback.get("from", {}).get("id", ""))
        username = callback.get("from", {}).get("username") or callback.get("from", {}).get("first_name", "")
        data = str(callback.get("data", ""))
        callback_id = str(callback.get("id", ""))

        # Answer callback query to remove loading state
        if self._client and callback_id:
            try:
                await self._client.post(
                    f"{self._base}/answerCallbackQuery",
                    json={"callback_query_id": callback_id},
                )
            except Exception:
                pass

        if not chat_id:
            return
        inbound = InboundMessage(
            channel=self._name, chat_id=chat_id, user_id=user_id,
            username=username, text=f"[callback:{data}]",
            message_id=str(msg.get("message_id", "")),
            metadata={"callback_data": data, "callback_query_id": callback_id},
        )
        await self._handle_inbound(inbound)

    async def _download_file(self, file_id: str) -> Optional[bytes]:
        """Download a file from Telegram by file_id."""
        if not self._client:
            return None
        try:
            resp = await self._client.post(
                f"{self._base}/getFile", json={"file_id": file_id},
            )
            data = resp.json()
            if not data.get("ok"):
                return None
            file_path = data["result"].get("file_path", "")
            if not file_path:
                return None
            dl_url = f"https://api.telegram.org/file/bot{self._token}/{file_path}"
            dl_resp = await self._client.get(dl_url, timeout=60.0)
            dl_resp.raise_for_status()
            return dl_resp.content
        except Exception as exc:
            logger.warning("telegram.download_failed", file_id=file_id, error=str(exc))
            return None

    # ── Send ─────────────────────────────────────────────────────────────────

    async def send(self, msg: OutboundMessage) -> None:
        if not self._client:
            self._client = httpx.AsyncClient(timeout=30.0)

        html = md_to_telegram(msg.text)
        chunks = chunk_text(html, TELEGRAM_MAX)

        for chunk in chunks:
            payload: dict[str, Any] = {
                "chat_id": msg.chat_id,
                "text": chunk,
                "parse_mode": self._parse_mode,
            }
            if msg.reply_to:
                payload["reply_to_message_id"] = msg.reply_to
            if msg.thread_id:
                payload["message_thread_id"] = msg.thread_id

            try:
                resp = await self._client.post(
                    f"{self._base}/sendMessage", json=payload, timeout=30.0,
                )
                if not resp.json().get("ok"):
                    logger.warning("telegram.send_failed",
                                   chat=msg.chat_id, error=resp.json().get("description"))
            except Exception as exc:
                logger.error("telegram.send_error", chat=msg.chat_id, error=str(exc))

    async def send_typing(self, chat_id: str) -> None:
        """Send typing action to indicate processing."""
        if not self._client:
            return
        try:
            await self._client.post(
                f"{self._base}/sendChatAction",
                json={"chat_id": chat_id, "action": "typing"},
                timeout=5.0,
            )
        except Exception:
            pass

    async def edit_message(self, chat_id: str, message_id: str, text: str) -> None:
        """Edit an existing message (for streaming responses)."""
        if not self._client:
            return
        html = md_to_telegram(text)
        if len(html) > TELEGRAM_MAX:
            html = html[:TELEGRAM_MAX - 3] + "..."
        try:
            await self._client.post(
                f"{self._base}/editMessageText",
                json={"chat_id": chat_id, "message_id": int(message_id),
                      "text": html, "parse_mode": self._parse_mode},
                timeout=10.0,
            )
        except Exception as exc:
            logger.debug("telegram.edit_failed", chat=chat_id, error=str(exc))

    async def send_inline_keyboard(
        self, chat_id: str, text: str, buttons: list[list[dict]]
    ) -> Optional[str]:
        """Send a message with inline keyboard buttons.

        buttons: [[{"text": "Label", "callback_data": "data"}, ...], ...]
        Returns message_id of sent message.
        """
        if not self._client:
            return None
        html = md_to_telegram(text)
        payload = {
            "chat_id": chat_id,
            "text": html,
            "parse_mode": self._parse_mode,
            "reply_markup": {"inline_keyboard": buttons},
        }
        try:
            resp = await self._client.post(
                f"{self._base}/sendMessage", json=payload, timeout=15.0,
            )
            data = resp.json()
            if data.get("ok"):
                return str(data["result"]["message_id"])
        except Exception as exc:
            logger.error("telegram.send_keyboard_error", chat=chat_id, error=str(exc))
        return None

    async def get_profile(self, user_id: str) -> dict:
        """Get basic user profile info from Telegram."""
        if not self._client:
            return {}
        try:
            resp = await self._client.post(
                f"{self._base}/getChat", json={"chat_id": user_id}, timeout=10.0,
            )
            data = resp.json()
            if data.get("ok"):
                result = data["result"]
                return {
                    "id": str(result.get("id", "")),
                    "name": result.get("first_name", "") + " " + result.get("last_name", ""),
                    "username": result.get("username", ""),
                }
        except Exception:
            pass
        return {}

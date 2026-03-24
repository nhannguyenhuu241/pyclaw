"""Telegram command routing — /start, /help, /pair, /stop, custom commands.

Mirrors Go's internal/channels/telegram/commands.go + commands_pairing.go.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from pyclaw.channels.protocol import InboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.telegram_commands")

# Built-in command handlers
CommandHandler = Callable[[InboundMessage, Any], None]  # (msg, channel) → None

_BUILTIN_COMMANDS = {
    "start": "👋 Hello! I'm ready to help. Send me a message.",
    "help": (
        "**Available commands:**\n"
        "/start — Welcome message\n"
        "/help — This help text\n"
        "/pair — Pair a new device\n"
        "/stop — Stop current processing\n"
        "/clear — Clear session history"
    ),
}


class TelegramCommandRouter:
    """Routes /command messages to registered handlers."""

    def __init__(self) -> None:
        self._handlers: dict[str, CommandHandler] = {}
        self._pairing_store = None

    def register(self, command: str, handler: CommandHandler) -> None:
        """Register a handler for a /command (without the slash)."""
        self._handlers[command.lstrip("/")] = handler

    def set_pairing_store(self, store: Any) -> None:
        self._pairing_store = store

    async def dispatch(self, text: str, msg: InboundMessage, channel: Any) -> Optional[str]:
        """Dispatch a /command. Returns reply text or None to forward as regular message.

        Returns None if command should be treated as regular text (forward to agent).
        Returns str if command has a built-in reply (send directly without agent).
        """
        if not text.startswith("/"):
            return None

        parts = text.split()
        cmd = parts[0].lstrip("/").split("@")[0].lower()
        args = " ".join(parts[1:]) if len(parts) > 1 else ""

        # Check registered handlers
        handler = self._handlers.get(cmd)
        if handler:
            await handler(msg, channel)
            return ""  # handler sends own reply

        # Built-in commands
        if cmd == "start":
            return _BUILTIN_COMMANDS["start"]

        if cmd == "help":
            return _BUILTIN_COMMANDS["help"]

        if cmd == "clear":
            return "✓ Session cleared. What would you like to do?"

        if cmd == "stop":
            # Signal to cancel current run
            return None  # Forward to agent as regular message for handling

        if cmd == "pair":
            return await self._handle_pair(msg, channel, args)

        # Unknown command — forward as regular message to agent
        return None

    async def _handle_pair(self, msg: InboundMessage, channel: Any, code: str) -> str:
        """Handle /pair [code] command."""
        if not code:
            return (
                "To pair a device:\n"
                "1. Open the GoClaw dashboard\n"
                "2. Go to Settings → Pair Device\n"
                "3. Use `/pair CODE` with the 8-character code shown"
            )
        if not self._pairing_store:
            return "Pairing service not available."
        try:
            device = await self._pairing_store.approve_pairing(
                code.upper().strip(),
                approved_by=msg.user_id,
            )
            if device:
                return f"✓ Device paired successfully! The device now has access to this agent."
            return "❌ Invalid or expired pairing code. Please try again."
        except Exception as exc:
            logger.warning("telegram.pair_failed", error=str(exc))
            return "❌ Pairing failed. Please try again."


# Global command router singleton per channel
_routers: dict[str, TelegramCommandRouter] = {}


def get_router(channel_name: str) -> TelegramCommandRouter:
    if channel_name not in _routers:
        _routers[channel_name] = TelegramCommandRouter()
    return _routers[channel_name]

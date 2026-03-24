"""Message tool — send a message to a channel.

Mirrors Go's internal/tools/message.go.
"""
from __future__ import annotations

from typing import Any

from pyclaw.tools.registry import ToolResult


class MessageTool:
    def tool_name(self) -> str:
        return "message"

    def tool_description(self) -> str:
        return "Send a message to a messaging channel (Telegram, Slack, Discord, etc.)."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["channel", "chat_id", "text"],
            "properties": {
                "channel": {
                    "type": "string",
                    "description": "Channel name (e.g. 'telegram', 'slack', 'discord')",
                },
                "chat_id": {
                    "type": "string",
                    "description": "Target chat/channel/room ID",
                },
                "text": {
                    "type": "string",
                    "description": "Message text (supports markdown)",
                },
                "thread_id": {
                    "type": "string",
                    "description": "Thread/reply-to ID (optional)",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        channel = str(arguments.get("channel") or "")
        chat_id = str(arguments.get("chat_id") or "")
        text = str(arguments.get("text") or "")
        thread_id = str(arguments.get("thread_id") or "")

        if not channel or not chat_id or not text:
            return ToolResult.error("channel, chat_id, and text are required")

        from pyclaw.channels.manager import get_channel_manager
        from pyclaw.channels.protocol import OutboundMessage

        mgr = get_channel_manager()
        if not mgr:
            return ToolResult.error("channel manager not initialized")

        msg = OutboundMessage(
            channel=channel,
            chat_id=chat_id,
            text=text,
            thread_id=thread_id,
        )
        try:
            await mgr.send(msg)
            return ToolResult.ok(f"Message sent to {channel}:{chat_id}")
        except Exception as exc:
            return ToolResult.error(f"failed to send message: {exc}")

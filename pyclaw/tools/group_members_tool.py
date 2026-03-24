"""Group members tool — list members of a channel group chat.

Mirrors Go's internal/tools/group_members.go.
Primarily for Feishu group chats; falls back to generic list.
"""
from __future__ import annotations

from typing import Any

from pyclaw.tools.registry import ToolResult


class ListGroupMembersTool:
    """List members of a channel group chat."""

    def __init__(self, channel_manager=None) -> None:
        self._mgr = channel_manager

    def tool_name(self) -> str:
        return "list_group_members"

    def tool_description(self) -> str:
        return "List members of a group chat on a supported channel (Feishu, Telegram groups)."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["channel", "chat_id"],
            "properties": {
                "channel": {"type": "string", "description": "Channel name (e.g. 'feishu', 'telegram')"},
                "chat_id": {"type": "string", "description": "Group chat ID"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        channel = str(arguments.get("channel") or "")
        chat_id = str(arguments.get("chat_id") or "")
        if not channel or not chat_id:
            return ToolResult.error("channel and chat_id are required")

        mgr = self._mgr
        if mgr is None:
            try:
                from pyclaw.channels.manager import get_channel_manager
                mgr = get_channel_manager()
            except Exception:
                pass

        if not mgr:
            return ToolResult.error("channel manager not available")

        ch = mgr.get(channel)
        if not ch:
            return ToolResult.error(f"channel '{channel}' not configured")

        # Try to get group members if channel supports it
        list_members = getattr(ch, "list_group_members", None)
        if not list_members:
            return ToolResult.error(f"channel '{channel}' does not support listing group members")

        try:
            members = await list_members(chat_id)
            if not members:
                return ToolResult.ok(f"No members found in group {chat_id}")
            lines = [f"Members of group {chat_id} ({len(members)}):"]
            for m in members:
                if isinstance(m, dict):
                    lines.append(f"- {m.get('name', '?')} (id: {m.get('id', '?')})")
                else:
                    lines.append(f"- {m}")
            return ToolResult.ok("\n".join(lines))
        except Exception as exc:
            return ToolResult.error(f"failed to list members: {exc}")

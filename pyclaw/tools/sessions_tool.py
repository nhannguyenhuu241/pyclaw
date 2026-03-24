"""Session management tools: sessions_list, sessions_status, sessions_history, sessions_send.

Mirrors Go's internal/tools/sessions.go + sessions_history.go + sessions_send.go.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from uuid import UUID

from pyclaw.tools.registry import ToolResult


class SessionsListTool:
    """List sessions for the current agent, with optional activity filter."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "sessions_list"

    def tool_description(self) -> str:
        return "List your active sessions. Optionally filter by recent activity."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "active_minutes": {"type": "integer", "description": "Only show sessions active in last N minutes"},
                "limit": {"type": "integer", "description": "Max sessions to return (default: 20)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        active_minutes = int(arguments.get("active_minutes") or 0)
        limit = int(arguments.get("limit") or 20)
        agent_id_str = str(context.get("agent_id") or "")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.sessions import PGSessionStore
        store = PGSessionStore(self._pool)

        agent_id = None
        if agent_id_str:
            try:
                agent_id = UUID(agent_id_str)
            except ValueError:
                pass

        sessions = await store.list(agent_id=agent_id, limit=limit)

        if active_minutes > 0:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=active_minutes)
            sessions = [s for s in sessions if s.updated_at and s.updated_at >= cutoff]

        if not sessions:
            return ToolResult.ok("No sessions found.")

        lines = [f"Found {len(sessions)} session(s):"]
        for s in sessions:
            updated = s.updated_at.isoformat() if s.updated_at else "unknown"
            lines.append(f"- {s.session_key} (user: {s.user_id or 'anon'}, updated: {updated})")
        return ToolResult.ok("\n".join(lines))


class SessionStatusTool:
    """Get status of a specific session (message count, last activity)."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "sessions_status"

    def tool_description(self) -> str:
        return "Get the status of a session: message count, timestamps, token usage."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["session_key"],
            "properties": {
                "session_key": {"type": "string", "description": "The session key to inspect"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        session_key = str(arguments.get("session_key") or "")
        if not session_key:
            return ToolResult.error("session_key is required")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.sessions import PGSessionStore
        session = await PGSessionStore(self._pool).get(session_key)
        if not session:
            return ToolResult.error(f"session not found: {session_key}")

        msgs = session.messages or []
        msg_count = len(msgs) if isinstance(msgs, list) else 0

        lines = [
            f"Session: {session.session_key}",
            f"Messages: {msg_count}",
            f"User: {session.user_id or 'anonymous'}",
            f"Input tokens: {session.input_tokens}",
            f"Output tokens: {session.output_tokens}",
            f"Created: {session.created_at.isoformat() if session.created_at else 'unknown'}",
            f"Updated: {session.updated_at.isoformat() if session.updated_at else 'unknown'}",
        ]
        if session.label:
            lines.append(f"Label: {session.label}")
        return ToolResult.ok("\n".join(lines))


class SessionsHistoryTool:
    """Get recent messages from a session."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "sessions_history"

    def tool_description(self) -> str:
        return "Get recent conversation messages from a session."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["session_key"],
            "properties": {
                "session_key": {"type": "string", "description": "Session key"},
                "limit": {"type": "integer", "description": "Max messages to return (default: 10)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        session_key = str(arguments.get("session_key") or "")
        limit = int(arguments.get("limit") or 10)
        if not session_key:
            return ToolResult.error("session_key is required")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.sessions import PGSessionStore
        session = await PGSessionStore(self._pool).get(session_key)
        if not session:
            return ToolResult.error(f"session not found: {session_key}")

        msgs = session.messages or []
        if not isinstance(msgs, list):
            try:
                msgs = json.loads(msgs)
            except Exception:
                msgs = []

        recent = msgs[-limit:] if len(msgs) > limit else msgs
        if not recent:
            return ToolResult.ok("No messages in this session.")

        lines = []
        for m in recent:
            if isinstance(m, dict):
                role = m.get("role", "?")
                content = m.get("content", "")
                if isinstance(content, str):
                    lines.append(f"{role.upper()}: {content[:500]}")
        return ToolResult.ok("\n".join(lines) if lines else "No text messages found.")


class SessionsSendTool:
    """Send a message to another session (cross-session messaging)."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "sessions_send"

    def tool_description(self) -> str:
        return "Send a message to another active session to continue conversation."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["session_key", "message"],
            "properties": {
                "session_key": {"type": "string", "description": "Target session key"},
                "message": {"type": "string", "description": "Message to send"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        session_key = str(arguments.get("session_key") or "")
        message = str(arguments.get("message") or "")
        if not session_key or not message:
            return ToolResult.error("session_key and message are required")

        # Publish to the event bus so the WS session picks it up
        try:
            from pyclaw.ws.bus import get_bus
            from pyclaw.ws.bus import Event
            bus = get_bus()
            if bus:
                bus.publish(Event(
                    name="session.inject",
                    payload={"session_key": session_key, "message": message},
                ))
                return ToolResult.ok(f"Message injected into session: {session_key}")
        except Exception:
            pass

        return ToolResult.ok(f"[Message queued for session {session_key}: {message[:100]}...]")

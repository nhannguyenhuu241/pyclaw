"""Agent resolver helper functions."""
from __future__ import annotations


def build_agent_session_key(agent_id: str, channel: str, user_id: str) -> str:
    """Build canonical session key: agent:{id}:{channel}:{user_id}"""
    return f"agent:{agent_id}:{channel}:{user_id}"


def parse_agent_id_from_session_key(session_key: str) -> str:
    """Extract agent_id from session key."""
    parts = session_key.split(":", 3)
    return parts[1] if len(parts) >= 2 else ""


def parse_channel_from_session_key(session_key: str) -> str:
    parts = session_key.split(":", 3)
    return parts[2] if len(parts) >= 3 else ""


def parse_user_id_from_session_key(session_key: str) -> str:
    parts = session_key.split(":", 3)
    return parts[3] if len(parts) >= 4 else ""


def is_subagent_session(session_key: str) -> bool:
    """Subagent sessions contain ':subagent:' in the key."""
    return ":subagent:" in session_key


def is_cron_session(session_key: str) -> bool:
    return ":cron:" in session_key

"""Session key builder and parser.

Mirrors Go's internal/sessions/key.go.
All session keys follow: agent:{agentId}:{rest}
"""
from pyclaw.sessions.key import (
    build_session_key, build_group_topic_session_key,
    build_dm_thread_session_key, build_subagent_session_key,
    build_team_session_key, build_cron_session_key,
    build_heartbeat_session_key, build_ws_session_key,
    parse_session_key,
    is_subagent_session, is_cron_session, is_team_session,
    is_heartbeat_session, is_ws_session,
    PEER_DIRECT, PEER_GROUP,
)

__all__ = [
    "build_session_key", "build_group_topic_session_key",
    "build_dm_thread_session_key", "build_subagent_session_key",
    "build_team_session_key", "build_cron_session_key",
    "build_heartbeat_session_key", "build_ws_session_key",
    "parse_session_key",
    "is_subagent_session", "is_cron_session", "is_team_session",
    "is_heartbeat_session", "is_ws_session",
    "PEER_DIRECT", "PEER_GROUP",
]

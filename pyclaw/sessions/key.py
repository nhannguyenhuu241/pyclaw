"""Session key builder and parser.

Mirrors Go's internal/sessions/key.go.

Session key format: agent:{agentId}:{rest}
Where {rest} depends on session type:
  DM:          {channel}:direct:{peerId}
  Group:       {channel}:group:{groupId}
  Forum topic: {channel}:group:{groupId}:topic:{topicId}
  Subagent:    subagent:{label}
  Cron:        cron:{jobId}
  Heartbeat:   heartbeat (or heartbeat:isolated)
  WS:          ws:{conversationId}
  Team:        team:{teamId}:{chatId}
"""
from __future__ import annotations

PEER_DIRECT = "direct"
PEER_GROUP = "group"


def build_session_key(agent_id: str, channel: str, kind: str, chat_id: str) -> str:
    """Build canonical agent session key for a channel conversation.

    DM:    agent:{agentId}:{channel}:direct:{peerId}
    Group: agent:{agentId}:{channel}:group:{chatID}
    """
    return f"agent:{agent_id}:{channel}:{kind}:{chat_id}"


def build_group_topic_session_key(agent_id: str, channel: str, chat_id: str, topic_id: int | str) -> str:
    """agent:{agentId}:{channel}:group:{chatID}:topic:{topicID}"""
    return f"agent:{agent_id}:{channel}:group:{chat_id}:topic:{topic_id}"


def build_dm_thread_session_key(agent_id: str, channel: str, peer_id: str, thread_id: str) -> str:
    """agent:{agentId}:{channel}:direct:{peerId}:thread:{threadId}"""
    return f"agent:{agent_id}:{channel}:direct:{peer_id}:thread:{thread_id}"


def build_subagent_session_key(agent_id: str, label: str) -> str:
    """agent:{agentId}:subagent:{label}"""
    return f"agent:{agent_id}:subagent:{label}"


def build_team_session_key(agent_id: str, team_id: str, chat_id: str) -> str:
    """agent:{agentId}:team:{teamId}:{chatId}"""
    return f"agent:{agent_id}:team:{team_id}:{chat_id}"


def build_cron_session_key(agent_id: str, job_id: str) -> str:
    """agent:{agentId}:cron:{jobId}"""
    return f"agent:{agent_id}:cron:{job_id}"


def build_heartbeat_session_key(agent_id: str, isolated: bool = False) -> str:
    """agent:{agentId}:heartbeat  or  agent:{agentId}:heartbeat:isolated"""
    if isolated:
        return f"agent:{agent_id}:heartbeat:isolated"
    return f"agent:{agent_id}:heartbeat"


def build_ws_session_key(agent_id: str, conversation_id: str) -> str:
    """agent:{agentId}:ws:{conversationId}"""
    return f"agent:{agent_id}:ws:{conversation_id}"


def build_agent_main_session_key(agent_id: str, main_key: str) -> str:
    """Returns a scoped key pointing to the main session."""
    return f"agent:{agent_id}:{main_key}"


def build_scoped_session_key(
    agent_id: str,
    channel: str,
    kind: str,
    chat_id: str,
    scope: str = "",
    dm_scope: str = "",
    main_key: str = "",
) -> str:
    """Build a scoped session key (for multi-context agents)."""
    if scope:
        return f"agent:{agent_id}:{channel}:{kind}:{chat_id}:scope:{scope}"
    return build_session_key(agent_id, channel, kind, chat_id)


def parse_session_key(key: str) -> tuple[str, str]:
    """Parse a session key into (agentId, rest).

    Returns ("", "") for invalid keys.
    """
    if not key.startswith("agent:"):
        return "", ""
    rest = key[len("agent:"):]
    parts = rest.split(":", 1)
    if len(parts) < 2:
        return parts[0], ""
    return parts[0], parts[1]


# ── Session type classifiers ──────────────────────────────────────────────────

def is_subagent_session(key: str) -> bool:
    _, rest = parse_session_key(key)
    return rest.startswith("subagent:")


def is_cron_session(key: str) -> bool:
    _, rest = parse_session_key(key)
    return rest.startswith("cron:")


def is_team_session(key: str) -> bool:
    _, rest = parse_session_key(key)
    return rest.startswith("team:")


def is_heartbeat_session(key: str) -> bool:
    _, rest = parse_session_key(key)
    return rest == "heartbeat" or rest.startswith("heartbeat:")


def is_ws_session(key: str) -> bool:
    _, rest = parse_session_key(key)
    return rest.startswith("ws:")

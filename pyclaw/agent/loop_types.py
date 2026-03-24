"""Agent loop type definitions.

Mirrors Go internal/agent/loop_types.go.
Provides AgentEvent, AgentEventType, RunKind, and RunResult dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional
from uuid import UUID


class AgentEventType(str, Enum):
    RUN_STARTED = "run.started"
    RUN_COMPLETED = "run.completed"
    RUN_FAILED = "run.failed"
    CHUNK = "chunk"
    TOOL_CALL = "tool.call"
    TOOL_RESULT = "tool.result"
    THINKING = "thinking"
    STATUS = "status"


@dataclass
class AgentEvent:
    type: AgentEventType
    agent_id: str = ""
    run_id: str = ""
    session_key: str = ""
    user_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    channel: str = ""
    chat_id: str = ""
    team_id: str = ""
    tenant_id: Optional[UUID] = None


class RunKind(str, Enum):
    CHAT = "chat"
    CRON = "cron"
    SPAWN = "spawn"
    TEAM = "team"
    DELEGATION = "delegation"
    DIRECT = "direct"


@dataclass
class RunResult:
    text: str = ""
    ok: bool = True
    error: str = ""
    run_id: str = ""
    session_key: str = ""
    tool_calls_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: float = 0.0
    compacted: bool = False

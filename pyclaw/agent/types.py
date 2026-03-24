"""Agent loop types — mirrors Go's agent/loop_types.go (RunRequest, RunResult, AgentEvent)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID


@dataclass
class RunRequest:
    session_key: str
    message: str
    run_id: str
    user_id: str = ""
    channel: str = ""
    channel_type: str = ""
    chat_id: str = ""
    peer_kind: str = "direct"
    stream: bool = False
    extra_system_prompt: str = ""
    history_limit: int = 0
    run_kind: str = ""        # "", "delegation", "announce"
    model_override: str = ""
    max_iterations: int = 0   # 0 = use agent default


@dataclass
class RunResult:
    content: str = ""
    run_id: str = ""
    iterations: int = 0
    usage: Optional[Any] = None   # providers.Usage


@dataclass
class AgentEvent:
    type: str   # "run.started", "run.completed", "run.failed", "chunk", "tool.call", "tool.result"
    agent_id: str = ""
    run_id: str = ""
    payload: Any = None
    user_id: str = ""
    channel: str = ""
    chat_id: str = ""

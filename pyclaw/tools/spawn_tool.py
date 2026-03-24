"""Subagent spawn tool — spawn background subagents for parallel tasks.

Mirrors Go's internal/tools/subagent_spawn_tool.go.

Modes:
- sync (default): block until subagent finishes, return result
- async: return immediately, subagent announces result via event bus when done

Depth limiting: prevents runaway subagent trees (max depth 5).
Workspace isolation: each subagent gets its own subdirectory.
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any

from pyclaw.tools.registry import ToolResult
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.spawn")

MAX_SUBAGENT_DEPTH = 5
MAX_CONCURRENT_SUBAGENTS = 10

# Global counter per session for concurrency limiting
_active_subagents: dict[str, int] = {}


class SpawnTool:
    """Spawn a subagent to handle a task, optionally waiting for its result."""

    def __init__(
        self,
        pool=None,
        encryption_key: str = "",
        parent_agent_id: str = "",
        depth: int = 0,
    ) -> None:
        self._pool = pool
        self._enc_key = encryption_key
        self._parent_id = parent_agent_id
        self._depth = depth

    def tool_name(self) -> str:
        return "spawn"

    def tool_description(self) -> str:
        return (
            "Spawn a subagent to handle a task in the background. "
            "The subagent runs independently with its own session. "
            "Use mode='async' for background tasks, mode='sync' to wait for the result."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["agent", "task"],
            "properties": {
                "agent": {
                    "type": "string",
                    "description": "Agent key (slug) of the subagent to spawn",
                },
                "task": {
                    "type": "string",
                    "description": "Task description for the subagent",
                },
                "mode": {
                    "type": "string",
                    "enum": ["sync", "async"],
                    "description": "sync: wait for result (default). async: return immediately.",
                },
                "label": {
                    "type": "string",
                    "description": "Label for the subagent session (for tracking)",
                },
                "max_iterations": {
                    "type": "integer",
                    "description": "Max agent loop iterations (default: 20)",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        agent_key = str(arguments.get("agent") or "")
        task = str(arguments.get("task") or "")
        mode = str(arguments.get("mode") or "sync")
        label = str(arguments.get("label") or f"spawn-{uuid.uuid4().hex[:6]}")
        max_iter = int(arguments.get("max_iterations") or 20)

        if not agent_key or not task:
            return ToolResult.error("agent and task are required")

        # Depth limiting — prevent recursive spawning
        if self._depth >= MAX_SUBAGENT_DEPTH:
            return ToolResult.error(
                f"Maximum subagent depth ({MAX_SUBAGENT_DEPTH}) reached. "
                "Cannot spawn more subagents from this level."
            )

        parent_session = str(context.get("session_key") or "")
        user_id = str(context.get("user_id") or "")
        parent_workspace = str(context.get("workspace") or ".")

        # Concurrency limiting
        session_key = parent_session or "global"
        active = _active_subagents.get(session_key, 0)
        if active >= MAX_CONCURRENT_SUBAGENTS:
            return ToolResult.error(
                f"Too many concurrent subagents ({active}). "
                "Wait for some to complete before spawning more."
            )

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        try:
            from pyclaw.store.pg.agents import PGAgentStore
            from pyclaw.providers.factory import ProviderFactory
            from pyclaw.agent.loop import AgentLoop, LoopConfig
            from pyclaw.agent.history import SessionHistory
            from pyclaw.agent.types import RunRequest
            from pyclaw.tools.builtin import build_default_registry
            from pyclaw.sessions.key import build_subagent_session_key

            agent_store = PGAgentStore(self._pool)
            agent = await agent_store.get_by_key(agent_key)
            if not agent:
                return ToolResult.error(f"agent '{agent_key}' not found")

            factory = ProviderFactory(self._pool, self._enc_key)
            provider = await factory.get(agent.provider)
            if not provider:
                return ToolResult.error(f"provider '{agent.provider}' not configured")

            # Create isolated workspace for subagent
            sess_key = build_subagent_session_key(agent.agent_key, label)
            subagent_workspace = str(Path(parent_workspace) / f"subagent_{label}")

            # Build registry with deeper spawn (incremented depth)
            tool_registry = build_default_registry(
                workspace=subagent_workspace,
                restrict_to_workspace=agent.restrict_to_workspace,
                pool=self._pool,
                encryption_key=self._enc_key,
            )
            # Inject depth-limited spawn tool
            tool_registry._tools["spawn"] = SpawnTool(
                self._pool, self._enc_key,
                parent_agent_id=agent.agent_key,
                depth=self._depth + 1,
            )

            loop_cfg = LoopConfig(
                agent_id=agent.agent_key,
                agent_uuid=agent.id,
                agent_type=agent.agent_type or "open",
                provider=provider,
                model=agent.model,
                context_window=agent.context_window or 200000,
                max_iterations=max_iter,
                workspace=subagent_workspace,
                tool_registry=tool_registry,
                session_history=SessionHistory(self._pool),
            )
            loop = AgentLoop(loop_cfg)
            run_req = RunRequest(
                session_key=sess_key,
                message=task,
                user_id=user_id,
                channel="subagent",
                run_kind="subagent",
                spawned_by=self._parent_id,
            )

            _active_subagents[session_key] = active + 1
            try:
                if mode == "async":
                    # Fire and forget — announce result via event bus
                    async def _run_and_announce():
                        try:
                            result = await loop.run(run_req)
                            from pyclaw.ws.bus import get_bus, Event
                            bus = get_bus()
                            if bus:
                                bus.publish(Event(
                                    name="subagent.completed",
                                    payload={
                                        "label": label,
                                        "agent": agent_key,
                                        "result": result.content[:500],
                                        "session_key": sess_key,
                                    },
                                    user_id=user_id,
                                ))
                        except Exception as exc:
                            logger.warning("spawn.async_failed", label=label, error=str(exc))
                        finally:
                            _active_subagents[session_key] = max(0, _active_subagents.get(session_key, 1) - 1)

                    asyncio.create_task(_run_and_announce(), name=f"spawn-{label}")
                    return ToolResult.ok(
                        f"Subagent '{agent_key}' spawned (label: {label}). "
                        f"It will announce its result when complete."
                    )
                else:
                    # Sync mode — wait for result
                    result = await loop.run(run_req)
                    return ToolResult.ok(result.content)
            finally:
                if mode == "sync":
                    _active_subagents[session_key] = max(0, _active_subagents.get(session_key, 1) - 1)

        except Exception as exc:
            logger.error("spawn.failed", agent=agent_key, error=str(exc))
            return ToolResult.error(f"spawn failed: {exc}")

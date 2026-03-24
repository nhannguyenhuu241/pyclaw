"""Subagent delegation tool.

Mirrors Go's internal/tools/subagent.go.
Allows an agent to delegate work to another agent.
"""
from __future__ import annotations

from typing import Any

from pyclaw.tools.registry import ToolResult


class SubagentTool:
    def __init__(self, pool=None, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    def tool_name(self) -> str:
        return "delegate"

    def tool_description(self) -> str:
        return (
            "Delegate a task to another specialized agent. "
            "Use when the task requires a skill or knowledge that a different agent has."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["agent", "message"],
            "properties": {
                "agent": {
                    "type": "string",
                    "description": "Agent key (slug) of the agent to delegate to",
                },
                "message": {
                    "type": "string",
                    "description": "Task description to pass to the subagent",
                },
                "context": {
                    "type": "string",
                    "description": "Additional context or instructions",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        agent_key = str(arguments.get("agent") or "")
        message = str(arguments.get("message") or "")
        extra_context = str(arguments.get("context") or "")

        if not agent_key or not message:
            return ToolResult.error("agent and message are required")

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

            agent_store = PGAgentStore(self._pool)
            agent = await agent_store.get_by_key(agent_key)
            if not agent:
                return ToolResult.error(f"agent '{agent_key}' not found")

            factory = ProviderFactory(self._pool, self._enc_key)
            provider = await factory.get(agent.provider)
            if not provider:
                return ToolResult.error(f"provider '{agent.provider}' not available")

            parent_agent_id = str(context.get("agent_id") or "")
            user_id = str(context.get("user_id") or "")
            sess_key = f"subagent:{parent_agent_id}:{agent_key}:{user_id}"

            tool_registry = build_default_registry(
                workspace=agent.workspace or ".",
                restrict_to_workspace=agent.restrict_to_workspace,
            )

            full_message = message
            if extra_context:
                full_message = f"{extra_context}\n\n{message}"

            loop_cfg = LoopConfig(
                agent_id=agent.agent_key,
                agent_uuid=agent.id,
                agent_type=agent.agent_type or "open",
                provider=provider,
                model=agent.model,
                context_window=agent.context_window or 200000,
                workspace=agent.workspace or ".",
                tool_registry=tool_registry,
                session_history=SessionHistory(self._pool),
            )
            loop = AgentLoop(loop_cfg)
            run_req = RunRequest(
                session_key=sess_key,
                message=full_message,
                user_id=user_id,
                channel="subagent",
                run_kind="subagent",
            )
            result = await loop.run(run_req)
            return ToolResult.ok(result.content)
        except Exception as exc:
            return ToolResult.error(f"delegation failed: {exc}")

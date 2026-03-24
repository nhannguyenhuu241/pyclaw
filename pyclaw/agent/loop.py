"""Agent loop — think → act → observe cycle.

Mirrors Go's agent/loop_run.go core.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Optional
from uuid import UUID

from pyclaw.agent.input_guard import InputGuard
from pyclaw.agent.sanitize import sanitize_assistant_content
from pyclaw.agent.systemprompt import SystemPromptConfig, build_system_prompt
from pyclaw.agent.types import AgentEvent, RunRequest, RunResult
from pyclaw.logging_config import get_logger
from pyclaw.providers.types import ChatRequest, ChatResponse, Message, Provider, ToolDefinition

logger = get_logger("pyclaw.agent.loop")

_DEFAULT_MAX_ITERATIONS = 20
_DEFAULT_MAX_TOOL_CALLS = 25
_DEFAULT_CONTEXT_WINDOW = 200000
_DEFAULT_MAX_TOKENS = 8192
_DEFAULT_MAX_MESSAGE_CHARS = 32000

# Compaction triggers at 75% of context window
_COMPACTION_THRESHOLD = 0.75


@dataclass
class LoopConfig:
    agent_id: str
    agent_uuid: UUID
    agent_type: str = "open"
    provider: Optional[Provider] = None
    model: str = ""
    context_window: int = _DEFAULT_CONTEXT_WINDOW
    max_tokens: int = _DEFAULT_MAX_TOKENS
    max_iterations: int = _DEFAULT_MAX_ITERATIONS
    max_tool_calls: int = _DEFAULT_MAX_TOOL_CALLS
    workspace: str = "."
    restrict_to_workspace: bool = True
    injection_action: str = "warn"  # "log" | "warn" | "block" | "off"
    max_message_chars: int = _DEFAULT_MAX_MESSAGE_CHARS
    on_event: Optional[Callable[[AgentEvent], None]] = None
    tool_registry: Optional[Any] = None   # ToolRegistry
    session_history: Optional[Any] = None # SessionHistory
    compaction_keep_last: int = 4
    extra_context_files: list = field(default_factory=list)


class AgentLoop:
    def __init__(self, cfg: LoopConfig) -> None:
        self._cfg = cfg
        self._input_guard = InputGuard() if cfg.injection_action != "off" else None

    def _emit(self, event: AgentEvent) -> None:
        if self._cfg.on_event:
            try:
                self._cfg.on_event(event)
            except Exception:
                pass

    # ── Compaction ────────────────────────────────────────────────────────

    def _estimate_tokens(self, messages: list[Message]) -> int:
        """Token estimation using history.estimate_tokens() (4 chars/token approx)."""
        from pyclaw.agent.history import estimate_tokens
        return estimate_tokens(messages)

    async def _compact_messages(
        self,
        messages: list[Message],
        system_prompt: str,
    ) -> list[Message]:
        """Summarize old messages, keep last N. Returns compacted list."""
        keep = self._cfg.compaction_keep_last
        min_keep = max(keep, len(messages) * 3 // 10)
        keep = max(keep, min_keep)

        if len(messages) <= keep + 2:
            return messages

        split = len(messages) - keep
        # Walk back to avoid splitting tool_use / tool_result pairs
        while split > 0:
            m = messages[split]
            if m.role == "tool" or (m.role == "assistant" and m.tool_calls):
                split -= 1
                continue
            break

        if split <= 1:
            return messages

        to_summarize = messages[:split]
        lines = []
        for m in to_summarize:
            if m.role == "user":
                lines.append(f"user: {m.content}")
            elif m.role == "assistant":
                lines.append(f"assistant: {sanitize_assistant_content(m.content)}")

        try:
            resp = await asyncio.wait_for(
                self._cfg.provider.chat(ChatRequest(
                    messages=[Message(
                        role="user",
                        content="Provide a concise summary of this conversation, preserving key findings:\n\n" + "\n".join(lines),
                    )],
                    model=self._cfg.model,
                    options={"max_tokens": 1024, "temperature": 0.3},
                )),
                timeout=30.0,
            )
            summary_msg = Message(
                role="user",
                content="[Summary of earlier conversation]\n" + sanitize_assistant_content(resp.content),
            )
            return [summary_msg] + messages[split:]
        except Exception as exc:
            logger.warning("compaction_failed", agent=self._cfg.agent_id, error=str(exc))
            return messages

    # ── Core run ─────────────────────────────────────────────────────────

    async def run(self, req: RunRequest) -> RunResult:
        run_id = req.run_id or str(uuid.uuid4())
        cfg = self._cfg

        self._emit(AgentEvent(
            type="run.started",
            agent_id=cfg.agent_id,
            run_id=run_id,
            payload={"message": req.message},
            user_id=req.user_id,
            channel=req.channel,
        ))

        try:
            result = await self._run_loop(req, run_id)
        except Exception as exc:
            logger.error("run_failed", agent=cfg.agent_id, run_id=run_id, error=str(exc))
            self._emit(AgentEvent(
                type="run.failed",
                agent_id=cfg.agent_id,
                run_id=run_id,
                payload={"error": str(exc)},
            ))
            raise

        self._emit(AgentEvent(
            type="run.completed",
            agent_id=cfg.agent_id,
            run_id=run_id,
            payload={"content": result.content[:200]},
            user_id=req.user_id,
            channel=req.channel,
        ))
        return result

    async def _run_loop(self, req: RunRequest, run_id: str) -> RunResult:
        cfg = self._cfg

        # ── Input guard + message prep (shared with run_stream) ──────────
        self._apply_input_guard(req.message)
        messages, tool_defs = await self._prepare_messages(req)
        tools = cfg.tool_registry

        # ── Think → Act → Observe loop ───────────────────────────────────
        max_iter = req.max_iterations or cfg.max_iterations
        total_input_tokens = 0
        total_output_tokens = 0
        tool_call_count = 0
        final_content = ""

        for iteration in range(max_iter):
            # Compaction check
            if cfg.context_window > 0:
                estimated_tokens = self._estimate_tokens(messages)
                if estimated_tokens > cfg.context_window * _COMPACTION_THRESHOLD:
                    system_msgs = [m for m in messages if m.role == "system"]
                    non_system = [m for m in messages if m.role != "system"]
                    compacted = await self._compact_messages(non_system, sys_prompt)
                    messages = system_msgs + compacted

            # ── Think (LLM call) ─────────────────────────────────────────
            model = req.model_override or cfg.model
            call_tools = tool_defs if tool_call_count < cfg.max_tool_calls else []

            chat_req = ChatRequest(
                messages=messages,
                tools=call_tools,
                model=model,
                options={
                    "max_tokens": cfg.max_tokens,
                    "temperature": 0.7,
                },
            )

            self._emit(AgentEvent(
                type="activity",
                agent_id=cfg.agent_id,
                run_id=run_id,
                payload={"phase": "thinking"},
            ))

            try:
                response = await cfg.provider.chat(chat_req)
            except Exception as exc:
                raise RuntimeError(f"LLM call failed: {exc}") from exc

            if response.usage:
                total_input_tokens += response.usage.prompt_tokens
                total_output_tokens += response.usage.completion_tokens

            # Append assistant message
            assistant_msg = Message(
                role="assistant",
                content=sanitize_assistant_content(response.content),
                thinking=response.thinking,
                tool_calls=response.tool_calls,
                raw_assistant_content=response.raw_assistant_content,
            )
            messages.append(assistant_msg)
            final_content = assistant_msg.content

            # ── Observe: no tool calls → done ────────────────────────────
            if not response.tool_calls or response.finish_reason == "stop":
                break

            # ── Act: execute tools ───────────────────────────────────────
            hit_tool_limit = False
            for tc in response.tool_calls:
                if tool_call_count >= cfg.max_tool_calls:
                    # Inject limit notice and break the tool loop; let LLM conclude
                    messages.append(Message(
                        role="tool",
                        tool_call_id=tc.id,
                        content="[Tool call limit reached. Please provide your final response without further tool use.]",
                        is_error=True,
                    ))
                    hit_tool_limit = True
                    break

                self._emit(AgentEvent(
                    type="tool.call",
                    agent_id=cfg.agent_id,
                    run_id=run_id,
                    payload={"name": tc.name, "arguments": tc.arguments},
                ))

                if tools:
                    tool_result = await tools.execute(tc.name, tc.arguments, {
                        "user_id": req.user_id,
                        "agent_id": str(cfg.agent_uuid),
                        "workspace": cfg.workspace,
                    })
                    result_content = tool_result.content
                    is_error = tool_result.is_error
                else:
                    result_content = f"Tool '{tc.name}' not available."
                    is_error = True

                tool_call_count += 1

                self._emit(AgentEvent(
                    type="tool.result",
                    agent_id=cfg.agent_id,
                    run_id=run_id,
                    payload={"name": tc.name, "result": result_content[:500], "is_error": is_error},
                ))

                messages.append(Message(
                    role="tool",
                    tool_call_id=tc.id,
                    content=result_content,
                    is_error=is_error,
                ))

        # ── Save session history ─────────────────────────────────────────
        if cfg.session_history:
            await cfg.session_history.save(
                session_key=req.session_key,
                agent_id=cfg.agent_uuid,
                user_id=req.user_id,
                messages=[m for m in messages if m.role != "system"],
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
            )

        from pyclaw.providers.types import Usage
        usage = Usage(
            prompt_tokens=total_input_tokens,
            completion_tokens=total_output_tokens,
            total_tokens=total_input_tokens + total_output_tokens,
        )

        return RunResult(
            content=final_content,
            run_id=run_id,
            iterations=iteration + 1,
            usage=usage,
        )

    def _apply_input_guard(self, message: str) -> None:
        """Run input guard; raises ValueError on block, logs on warn/log."""
        cfg = self._cfg
        if not self._input_guard or not message:
            return
        matched = self._input_guard.scan(message)
        if matched:
            if cfg.injection_action == "block":
                raise ValueError(f"Message blocked: injection patterns detected: {matched}")
            elif cfg.injection_action in ("warn", "log"):
                logger.warning("security.injection_detected",
                               agent=cfg.agent_id, patterns=matched)

    async def _prepare_messages(
        self, req: RunRequest,
    ) -> tuple[list[Message], list]:
        """Shared setup: load history, build system prompt, append user message."""
        cfg = self._cfg

        # Message size limit
        msg_text = req.message
        if cfg.max_message_chars > 0 and len(msg_text) > cfg.max_message_chars:
            msg_text = msg_text[:cfg.max_message_chars] + "\n[message truncated]"

        messages: list[Message] = []
        if cfg.session_history:
            _, messages = await cfg.session_history.load(
                session_key=req.session_key,
                agent_id=cfg.agent_uuid,
                user_id=req.user_id,
                limit=req.history_limit,
            )

        tools = cfg.tool_registry
        sys_prompt = build_system_prompt(SystemPromptConfig(
            agent_id=cfg.agent_id, workspace=cfg.workspace,
            tool_names=tools.names() if tools else [],
            extra_prompt=req.extra_system_prompt,
            mode="full" if req.run_kind == "" else "minimal",
            agent_type=cfg.agent_type,
        ))
        if sys_prompt and not any(m.role == "system" for m in messages):
            messages.insert(0, Message(role="system", content=sys_prompt))

        # Phase 47: Route media attachments via media tools
        media_description = ""
        if hasattr(req, "attachments") and req.attachments and tools:
            from pyclaw.agent.media_routing import route_media_to_tools
            media_description = await route_media_to_tools(
                req.attachments,
                tools,
                {"workspace": cfg.workspace, "user_id": req.user_id},
            )

        # Combine message with media descriptions
        full_message = msg_text
        if media_description:
            full_message = f"{msg_text}\n\n[Media content:]\n{media_description}"

        messages.append(Message(role="user", content=full_message))
        tool_defs = tools.definitions() if tools else []

        # Phase 47: Apply tool policy if configured
        if hasattr(cfg, "tool_policy") and cfg.tool_policy and tool_defs:
            from pyclaw.tools.tool_policy import ToolPolicy
            if isinstance(cfg.tool_policy, ToolPolicy):
                allowed_names = cfg.tool_policy.filter_tools([t.function.name for t in tool_defs])
                tool_defs = [t for t in tool_defs if t.function.name in set(allowed_names)]

        return messages, tool_defs

    # ── Streaming run ─────────────────────────────────────────────────────

    async def run_stream(self, req: RunRequest) -> AsyncIterator[str]:
        """Run agent loop with streaming. Yields content chunks."""
        run_id = req.run_id or str(uuid.uuid4())
        cfg = self._cfg

        # Apply input guard (same as non-streaming path)
        self._apply_input_guard(req.message)

        self._emit(AgentEvent(type="run.started", agent_id=cfg.agent_id, run_id=run_id,
                               payload={"message": req.message}))

        messages, tool_defs = await self._prepare_messages(req)

        # Single-shot streaming (no tool-use loop in stream mode)
        full_content = ""
        async for chunk in cfg.provider.chat_stream(
            ChatRequest(messages=messages, tools=tool_defs, model=cfg.model,
                        options={"max_tokens": cfg.max_tokens}),
        ):
            if chunk.content:
                full_content += chunk.content
                yield chunk.content
            if chunk.done:
                break

        # Save history
        if cfg.session_history and full_content:
            messages.append(Message(role="assistant", content=full_content))
            await cfg.session_history.save(
                session_key=req.session_key,
                agent_id=cfg.agent_uuid,
                user_id=req.user_id,
                messages=[m for m in messages if m.role != "system"],
            )

        self._emit(AgentEvent(type="run.completed", agent_id=cfg.agent_id, run_id=run_id))

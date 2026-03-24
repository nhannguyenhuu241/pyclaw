"""Agent loop run — core think→act→observe cycle entry point.

Mirrors Go internal/agent/loop_run.go (simplified).
Provides a standalone run_loop() function used by higher-level runners.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Callable, Optional

from pyclaw.agent.loop_types import AgentEvent, AgentEventType, RunKind, RunResult
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.loop_run")

_DEFAULT_MAX_ITERATIONS = 20
_DEFAULT_MAX_TOOL_CALLS = 25


def extract_text_from_response(response: Any) -> str:
    """Extract text content from LLM response object.

    Handles both dict-style and attribute-style responses.
    """
    if response is None:
        return ""
    # Attribute-style (provider ChatResponse dataclass/pydantic)
    content = getattr(response, "content", None)
    if content is not None:
        return content if isinstance(content, str) else str(content)
    # Dict-style fallback
    if isinstance(response, dict):
        return str(response.get("content", ""))
    return ""


def extract_tool_calls_from_response(response: Any) -> list[dict]:
    """Extract tool_use blocks from LLM response.

    Returns a list of dicts with keys: id, name, arguments.
    """
    if response is None:
        return []
    tool_calls = getattr(response, "tool_calls", None)
    if tool_calls is None and isinstance(response, dict):
        tool_calls = response.get("tool_calls", [])
    if not tool_calls:
        return []

    result = []
    for tc in tool_calls:
        if isinstance(tc, dict):
            result.append({
                "id": tc.get("id", str(uuid.uuid4())),
                "name": tc.get("name", ""),
                "arguments": tc.get("arguments", {}),
            })
        else:
            # Pydantic/dataclass ToolCall object
            result.append({
                "id": getattr(tc, "id", str(uuid.uuid4())),
                "name": getattr(tc, "name", ""),
                "arguments": getattr(tc, "arguments", {}),
            })
    return result


async def run_loop(
    messages: list[dict],
    provider: Any,
    tools: list,
    max_iterations: int = _DEFAULT_MAX_ITERATIONS,
    max_tool_calls: int = _DEFAULT_MAX_TOOL_CALLS,
    emit_fn: Optional[Callable] = None,
    loop_detector: Any = None,
) -> RunResult:
    """Core think→act→observe loop.

    - Calls provider.chat(messages, tools) to get LLM response
    - Executes tool calls if a tools registry is passed as a callable
    - Appends results to messages
    - Repeats until no tool calls or max iterations reached
    - Returns RunResult with final text and token counts

    Args:
        messages: Conversation history (dicts with role/content).
        provider: Any object with async .chat(request) method.
        tools: List of ToolDefinition objects passed to provider.
        max_iterations: Hard cap on think→act rounds.
        max_tool_calls: Hard cap on cumulative tool executions.
        emit_fn: Optional callable(AgentEvent) for streaming events.
        loop_detector: Optional object with .check(messages) -> bool.

    Returns:
        RunResult populated with final text, token counts, duration.
    """
    from pyclaw.providers.types import ChatRequest, Message

    run_id = str(uuid.uuid4())
    start_ms = time.monotonic() * 1000

    def _emit(event_type: AgentEventType, payload: dict | None = None) -> None:
        if emit_fn is None:
            return
        try:
            emit_fn(AgentEvent(
                type=event_type,
                run_id=run_id,
                payload=payload or {},
            ))
        except Exception:
            pass

    _emit(AgentEventType.RUN_STARTED, {"message_count": len(messages)})

    total_input_tokens = 0
    total_output_tokens = 0
    tool_call_count = 0
    final_text = ""
    iteration = 0

    # Normalize messages to Message objects for provider
    def _to_message(m: dict | Any) -> Message:
        if isinstance(m, Message):
            return m
        return Message(
            role=m.get("role", "user"),
            content=m.get("content", ""),
            tool_calls=m.get("tool_calls", []),
            tool_call_id=m.get("tool_call_id", ""),
            is_error=m.get("is_error", False),
        )

    msg_list: list[Message] = [_to_message(m) for m in messages]

    for iteration in range(max_iterations):
        # Loop detection hook
        if loop_detector is not None:
            try:
                if loop_detector.check(msg_list):
                    logger.warning("loop_run.loop_detected", run_id=run_id, iteration=iteration)
                    break
            except Exception:
                pass

        call_tools = tools if tool_call_count < max_tool_calls else []

        try:
            chat_req = ChatRequest(
                messages=msg_list,
                tools=call_tools,
                options={},
            )
            response = await provider.chat(chat_req)
        except Exception as exc:
            logger.error("loop_run.llm_failed", run_id=run_id, error=str(exc))
            _emit(AgentEventType.RUN_FAILED, {"error": str(exc)})
            return RunResult(
                ok=False,
                error=str(exc),
                run_id=run_id,
                duration_ms=(time.monotonic() * 1000) - start_ms,
            )

        # Accumulate tokens
        usage = getattr(response, "usage", None)
        if usage:
            total_input_tokens += getattr(usage, "prompt_tokens", 0)
            total_output_tokens += getattr(usage, "completion_tokens", 0)

        final_text = extract_text_from_response(response)

        # Emit text chunk event
        if final_text:
            _emit(AgentEventType.CHUNK, {"content": final_text})

        tool_calls = extract_tool_calls_from_response(response)

        # Append assistant message
        msg_list.append(Message(
            role="assistant",
            content=final_text,
            tool_calls=getattr(response, "tool_calls", []),
            raw_assistant_content=getattr(response, "raw_assistant_content", None),
        ))

        # No tool calls → done
        finish_reason = getattr(response, "finish_reason", "")
        if not tool_calls or finish_reason == "stop":
            break

        # Execute tool calls
        for tc in tool_calls:
            if tool_call_count >= max_tool_calls:
                msg_list.append(Message(
                    role="tool",
                    tool_call_id=tc["id"],
                    content="[Tool call limit reached. Please provide your final response without further tool use.]",
                    is_error=True,
                ))
                break

            _emit(AgentEventType.TOOL_CALL, {"name": tc["name"], "arguments": tc["arguments"]})

            # tools here is a list of ToolDefinition — actual execution requires a registry.
            # Callers that need tool execution should use AgentLoop directly.
            result_content = f"Tool '{tc['name']}' executed (no registry in run_loop)."
            is_error = False
            tool_call_count += 1

            _emit(AgentEventType.TOOL_RESULT, {
                "name": tc["name"],
                "result": result_content[:500],
                "is_error": is_error,
            })

            msg_list.append(Message(
                role="tool",
                tool_call_id=tc["id"],
                content=result_content,
                is_error=is_error,
            ))

    duration = (time.monotonic() * 1000) - start_ms
    _emit(AgentEventType.RUN_COMPLETED, {"content": final_text[:200]})

    return RunResult(
        text=final_text,
        ok=True,
        run_id=run_id,
        tool_calls_count=tool_call_count,
        input_tokens=total_input_tokens,
        output_tokens=total_output_tokens,
        duration_ms=duration,
    )

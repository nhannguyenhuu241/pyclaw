"""Chat completions — POST /v1/chat/completions

Wave 2: Full implementation using agent loop.
Supports OpenAI-compatible request format with agent routing via model field.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.routes.chat")
router = APIRouter(tags=["chat"])

# Agent-prefix model routing: "goclaw:<key>" or "agent:<key>"
def _extract_agent_key(model: str) -> str:
    for prefix in ("goclaw:", "agent:"):
        if model.startswith(prefix):
            return model[len(prefix):]
    return model  # treat model field as agent key directly if no prefix


async def _get_agent_and_provider(agent_key: str):
    """Load agent from DB and build its provider."""
    from pyclaw.store.pg.agents import PGAgentStore
    from pyclaw.providers.factory import ProviderFactory
    from pyclaw.crypto import decrypt

    cfg = get_config()
    pool = db_module.get()

    agent_store = PGAgentStore(pool)
    agent = await agent_store.get_by_key(agent_key)
    if not agent:
        return None, None

    factory = ProviderFactory(pool, cfg.encryption_key)
    provider = await factory.get(agent.provider)
    return agent, provider


@router.post("/v1/chat/completions", dependencies=[Depends(authenticate)])
async def chat_completions(request: Request) -> Any:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    body = await request.json()
    model = body.get("model", "default")
    messages_raw = body.get("messages", [])
    stream = bool(body.get("stream", False))

    if not messages_raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "messages is required"})

    # Last user message is the new input
    user_messages = [m for m in messages_raw if m.get("role") == "user"]
    if not user_messages:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "at least one user message is required"})
    last_user_message = user_messages[-1].get("content", "")

    agent_key = _extract_agent_key(model)

    # Load agent + provider
    try:
        pool = db_module.get()
        agent, provider = await _get_agent_and_provider(agent_key)
    except RuntimeError:
        # DB not initialized
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail={"error": "database not available"})

    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": f"agent '{agent_key}' not found"})

    # ACL: verify user has access to this agent
    agent_store = __import__("pyclaw.store.pg.agents", fromlist=["PGAgentStore"]).PGAgentStore
    if not await agent_store(pool).has_access(agent.id, user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail={"error": "access denied"})

    if not provider:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail={"error": f"provider '{agent.provider}' not configured"})

    # Build agent loop
    from pyclaw.agent.loop import AgentLoop, LoopConfig
    from pyclaw.agent.history import SessionHistory
    from pyclaw.agent.types import RunRequest
    from pyclaw.tools.builtin import build_default_registry

    session_history = SessionHistory(pool)
    session_key = f"agent:{agent.id}:api:{user_id}"
    run_id = str(uuid.uuid4())

    tool_registry = build_default_registry(
        workspace=agent.workspace or ".",
        restrict_to_workspace=agent.restrict_to_workspace,
    )

    loop_cfg = LoopConfig(
        agent_id=agent.agent_key,
        agent_uuid=agent.id,
        agent_type=agent.agent_type or "open",
        provider=provider,
        model=agent.model,
        context_window=agent.context_window or 200000,
        max_iterations=agent.max_tool_iterations or 20,
        workspace=agent.workspace or ".",
        restrict_to_workspace=agent.restrict_to_workspace,
        tool_registry=tool_registry,
        session_history=session_history,
    )
    loop = AgentLoop(loop_cfg)

    run_req = RunRequest(
        session_key=session_key,
        message=last_user_message,
        run_id=run_id,
        user_id=user_id,
        stream=stream,
    )

    if stream:
        async def _event_stream():
            async for chunk in loop.run_stream(run_req):
                import json
                data = json.dumps({
                    "id": f"chatcmpl-{run_id}",
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}],
                })
                yield f"data: {data}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    else:
        result = await loop.run(run_req)
        return {
            "id": f"chatcmpl-{run_id}",
            "object": "chat.completion",
            "model": model,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": result.content},
                "finish_reason": "stop",
            }],
            "usage": {
                "prompt_tokens": result.usage.prompt_tokens if result.usage else 0,
                "completion_tokens": result.usage.completion_tokens if result.usage else 0,
                "total_tokens": result.usage.total_tokens if result.usage else 0,
            },
        }

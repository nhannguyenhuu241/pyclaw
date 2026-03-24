"""OpenAI Responses API — POST /v1/responses

Mirrors Go internal/http/responses.go.
Implements the OpenAI Responses protocol (stateful thread-based API).
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.routes.responses")
router = APIRouter(tags=["responses"])


@router.post("/v1/responses", dependencies=[Depends(authenticate)])
async def create_response(request: Request) -> Any:
    """POST /v1/responses — OpenAI Responses API (stateful threads).

    Mirrors Go ResponsesHandler.ServeHTTP.
    Supports text input, session continuation via previous_response_id.
    """
    body = await request.json()
    model = str(body.get("model") or "")
    input_data = body.get("input") or body.get("messages") or []
    stream = bool(body.get("stream", False))
    previous_response_id = str(body.get("previous_response_id") or "")

    if not model:
        raise HTTPException(status_code=400, detail={
            "error": {"message": "model is required", "type": "invalid_request_error"}
        })

    if not input_data:
        raise HTTPException(status_code=400, detail={
            "error": {"message": "input is required", "type": "invalid_request_error"}
        })

    # Normalize input to messages list
    if isinstance(input_data, str):
        messages = [{"role": "user", "content": input_data}]
    elif isinstance(input_data, list):
        messages = input_data
    else:
        messages = [{"role": "user", "content": str(input_data)}]

    user_id = ctx_module.get_user_id() or "anon"
    cfg = get_config()

    # Extract agent ID from model field (same logic as chat/completions)
    agent_id = _extract_agent_id(model)
    session_key = f"resp:{previous_response_id}" if previous_response_id else f"resp:{uuid.uuid4()}"
    response_id = f"resp_{uuid.uuid4().hex[:24]}"

    try:
        from pyclaw.agent.loop import AgentLoop
        from pyclaw.agent.types import RunRequest
        from pyclaw.store.pg.agents import PGAgentStore
        from pyclaw.providers.factory import ProviderFactory

        pool = db_module.get()
        agent_store = PGAgentStore(pool)
        agent = await agent_store.get_by_key(agent_id) or await agent_store.get_default()
        if not agent:
            raise HTTPException(status_code=404, detail={
                "error": {"message": f"agent not found: {agent_id}", "type": "not_found"}
            })

        factory = ProviderFactory(pool, cfg.encryption_key)
        provider = await factory.get(agent.provider or cfg.agents.defaults.provider)
        if not provider:
            raise HTTPException(status_code=503, detail={
                "error": {"message": "no provider configured", "type": "service_unavailable"}
            })

        user_text = " ".join(
            m.get("content", "") if isinstance(m, dict) else str(m)
            for m in messages if isinstance(m, dict) and m.get("role") == "user"
        ) or str(messages[-1])

        req = RunRequest(
            session_key=session_key,
            user_id=user_id,
            message=user_text,
            agent_id=str(agent.id),
        )

        loop = AgentLoop(provider=provider, agent_cfg=agent)
        result = await loop.run(req)

        output_text = result.text if hasattr(result, "text") else str(result)

        response_body = {
            "id": response_id,
            "object": "response",
            "model": model,
            "output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": output_text}
            ]}],
            "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        }

        if stream:
            async def event_stream():
                import json
                yield f"data: {json.dumps({'type': 'response.created', 'response': response_body})}\n\n"
                yield f"data: {json.dumps({'type': 'response.output_text.delta', 'delta': output_text})}\n\n"
                yield f"data: {json.dumps({'type': 'response.completed', 'response': response_body})}\n\n"
                yield "data: [DONE]\n\n"
            return StreamingResponse(event_stream(), media_type="text/event-stream")

        return response_body

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("responses.error", error=str(exc))
        raise HTTPException(status_code=500, detail={
            "error": {"message": str(exc), "type": "internal_error"}
        })


def _extract_agent_id(model: str) -> str:
    """Extract agent ID from model string (e.g. 'goclaw/my-agent' → 'my-agent')."""
    if "/" in model:
        return model.split("/", 1)[1]
    return model or "default"

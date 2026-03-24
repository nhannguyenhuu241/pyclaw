"""Wake endpoint — POST /v1/agents/{agent_id}/wake

Mirrors Go's internal/http/wake.go.
External trigger: runs agent with a message via HTTP (no WS required).
"""
from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/agents/{agent_id}/wake", tags=["wake"])


@router.post("", dependencies=[Depends(authenticate)])
async def wake_agent(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Trigger an agent run via HTTP. Returns run_id."""
    from pyclaw.store.pg.agents import PGAgentStore
    from pyclaw.providers.factory import ProviderFactory
    from pyclaw.agent.loop import AgentLoop, LoopConfig
    from pyclaw.agent.history import SessionHistory
    from pyclaw.agent.types import RunRequest
    from pyclaw.tools.builtin import build_default_registry
    import asyncio

    body = await request.json()
    message = str(body.get("message") or "")
    if not message:
        raise HTTPException(status_code=400, detail={"error": "message is required"})

    session_key = str(body.get("session_key") or f"wake:{agent_id}:{uuid.uuid4().hex[:8]}")
    channel = str(body.get("channel") or "http")
    user_id = context.get_user_id() or str(body.get("user_id") or "wake")

    cfg = get_config()
    pool = db_module.get()

    agent_store = PGAgentStore(pool)
    agent = await agent_store.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})

    factory = ProviderFactory(pool, cfg.encryption_key)
    provider = await factory.get(agent.provider)
    if not provider:
        raise HTTPException(status_code=503, detail={"error": f"provider '{agent.provider}' not configured"})

    run_id = str(uuid.uuid4())
    tool_registry = build_default_registry(
        workspace=agent.workspace or ".",
        restrict_to_workspace=agent.restrict_to_workspace,
        pool=pool,
        encryption_key=cfg.encryption_key,
    )
    loop_cfg = LoopConfig(
        agent_id=agent.agent_key,
        agent_uuid=agent.id,
        agent_type=agent.agent_type or "open",
        provider=provider,
        model=agent.model,
        context_window=agent.context_window or 200000,
        workspace=agent.workspace or ".",
        tool_registry=tool_registry,
        session_history=SessionHistory(pool),
    )
    loop = AgentLoop(loop_cfg)
    run_req = RunRequest(
        session_key=session_key,
        message=message,
        run_id=run_id,
        user_id=user_id,
        channel=channel,
    )

    # Run in background — caller polls or uses WS for updates
    asyncio.create_task(loop.run(run_req), name=f"wake-{run_id}")

    return {"run_id": run_id, "session_key": session_key, "status": "queued"}

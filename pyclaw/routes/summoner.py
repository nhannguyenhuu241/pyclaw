"""Summoner endpoint — POST /v1/agents/{agent_id}/summoner

Mirrors Go's internal/http/summoner.go.
Regenerates agent prompts (IDENTITY.md / SOUL.md) via LLM based on agent description.
Simplified: single-shot, no streaming progress.
"""
from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/agents/{agent_id}/summoner", tags=["summoner"])

# In-memory job status store (restarted on server restart)
_jobs: dict[str, dict] = {}


@router.post("", dependencies=[Depends(authenticate)])
async def summon_agent(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Regenerate agent prompts via LLM. Returns job_id to poll for status."""
    from pyclaw.store.pg.agents import PGAgentStore
    from pyclaw.providers.factory import ProviderFactory
    import asyncio

    body = await request.json()
    instructions = str(body.get("instructions") or "")

    cfg = get_config()
    pool = db_module.get()

    agent_store = PGAgentStore(pool)
    agent = await agent_store.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})

    if not agent.frontmatter:
        raise HTTPException(status_code=400, detail={"error": "agent has no description to regenerate from"})

    factory = ProviderFactory(pool, cfg.encryption_key)
    provider = await factory.get(agent.provider)
    if not provider:
        raise HTTPException(status_code=503, detail={"error": "provider not configured"})

    job_id = str(uuid.uuid4())
    _jobs[job_id] = {"status": "running", "agent_id": str(agent_id)}

    async def _run():
        try:
            from pyclaw.providers.types import ChatRequest, Message
            prompt = (
                f"You are a creative AI agent designer. Based on this agent's description, "
                f"write a compelling IDENTITY.md system prompt that defines who this agent is.\n\n"
                f"Agent description: {agent.frontmatter}\n\n"
                f"Additional instructions: {instructions}\n\n"
                f"Write only the identity prompt content, starting with '# Who I Am':"
            )
            req = ChatRequest(
                messages=[Message(role="user", content=prompt)],
                model=agent.model,
                options={"max_tokens": 1024},
            )
            resp = await provider.chat(req)
            new_identity = resp.content

            # Save to agent workspace
            from pathlib import Path
            workspace = Path(agent.workspace or "~/.goclaw/workspace").expanduser()
            workspace.mkdir(parents=True, exist_ok=True)
            identity_path = workspace / "IDENTITY.md"
            identity_path.write_text(new_identity, encoding="utf-8")

            _jobs[job_id] = {"status": "done", "identity": new_identity[:200] + "..."}
        except Exception as exc:
            _jobs[job_id] = {"status": "failed", "error": str(exc)}

    asyncio.create_task(_run(), name=f"summoner-{job_id}")
    return {"job_id": job_id, "status": "running"}


@router.get("/status", dependencies=[Depends(authenticate)])
async def summoner_status(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Check status of a summoner job. Only the owning agent can view it."""
    job_id = str(request.query_params.get("job_id") or "")
    if not job_id or job_id not in _jobs:
        raise HTTPException(status_code=404, detail={"error": "job not found"})
    job = _jobs[job_id]
    # Ownership check: prevent IDOR across agents/users
    if job.get("agent_id") != str(agent_id):
        raise HTTPException(status_code=403, detail={"error": "access denied"})
    # Strip generated content from status response (only expose status/error)
    return {k: v for k, v in job.items() if k not in ("identity",)}

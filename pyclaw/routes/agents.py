"""Agent CRUD endpoints — /v1/agents

Mirrors Go's internal/http/agents.go response format exactly.
"""
from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.store.models import AgentData
from pyclaw.store.pg.agents import PGAgentStore

router = APIRouter(prefix="/v1/agents", tags=["agents"])

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,98}[a-z0-9]$|^[a-z0-9]$")


def _is_valid_slug(s: str) -> bool:
    return bool(_SLUG_RE.match(s)) if s else False


def _get_store() -> PGAgentStore:
    return PGAgentStore(db_module.get())


@router.get("", dependencies=[Depends(authenticate)])
async def list_agents() -> dict[str, Any]:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    store = _get_store()
    agents = await store.list_accessible(user_id)
    return {"agents": [a.model_dump(mode="json") for a in agents]}


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(authenticate)])
async def create_agent(request: Request) -> dict[str, Any]:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    body = await request.json()
    agent = AgentData(**{k: v for k, v in body.items() if k in AgentData.model_fields})

    if not _is_valid_slug(agent.agent_key):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "agent_key must be a valid slug"})

    store = _get_store()
    existing = await store.get_by_key(agent.agent_key)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail={"error": f"agent '{agent.agent_key}' already exists"})

    agent.owner_id = user_id
    cfg = get_config()
    if not agent.workspace:
        agent.workspace = f"{cfg.agents.defaults.workspace}/{agent.agent_key}"
    if not agent.provider:
        agent.provider = cfg.agents.defaults.provider
    if not agent.model:
        agent.model = cfg.agents.defaults.model
    if agent.context_window <= 0:
        agent.context_window = cfg.agents.defaults.context_window
    if agent.max_tool_iterations <= 0:
        agent.max_tool_iterations = cfg.agents.defaults.max_tool_iterations
    if not agent.agent_type:
        agent.agent_type = "open"
    agent.restrict_to_workspace = True
    if not agent.memory_config:
        agent.memory_config = {"enabled": True}

    created = await store.create(agent)
    return {"agent": created.model_dump(mode="json")}


@router.get("/{agent_id}", dependencies=[Depends(authenticate)])
async def get_agent(agent_id: str) -> dict[str, Any]:
    user_id = context.get_user_id()
    store = _get_store()

    # Support both UUID and agent_key lookup
    agent = None
    try:
        uid = UUID(agent_id)
        agent = await store.get_by_id(uid)
    except ValueError:
        agent = await store.get_by_key(agent_id)

    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": "agent not found"})

    # ACL check: must own, have a share grant, or it must be a default agent
    if not await store.has_access(agent.id, user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail={"error": "access denied"})

    return {"agent": agent.model_dump(mode="json")}


@router.put("/{agent_id}", dependencies=[Depends(authenticate)])
async def update_agent(agent_id: str, request: Request) -> dict[str, Any]:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    store = _get_store()
    try:
        uid = UUID(agent_id)
        existing = await store.get_by_id(uid)
    except ValueError:
        existing = await store.get_by_key(agent_id)

    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": "agent not found"})
    if existing.owner_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail={"error": "access denied"})

    body = await request.json()
    # Remove immutable fields
    for immutable in ("id", "agent_key", "owner_id", "created_at"):
        body.pop(immutable, None)

    updated = await store.update(existing.id, body)
    return {"agent": updated.model_dump(mode="json")}


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(authenticate)])
async def delete_agent(agent_id: str) -> None:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    store = _get_store()
    try:
        uid = UUID(agent_id)
        existing = await store.get_by_id(uid)
    except ValueError:
        existing = await store.get_by_key(agent_id)

    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": "agent not found"})
    if existing.owner_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail={"error": "access denied"})

    deleted = await store.delete(existing.id, user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": "agent not found"})

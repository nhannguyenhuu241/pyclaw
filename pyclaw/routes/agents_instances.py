"""Agent channel instances endpoint — /v1/agents/{id}/instances

Mirrors Go's internal/http/agents_instances.go.
List channel instances configured for a specific agent.
Includes per-user instance file management and metadata.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/agents/{agent_id}/instances", tags=["agent-instances"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_agent_instances(agent_id: UUID) -> dict[str, Any]:
    """List channel instances that route to this agent."""
    from pyclaw.store.pg.channel_instances import PGChannelInstanceStore
    from pyclaw.config import get as get_config
    cfg = get_config()
    store = PGChannelInstanceStore(db_module.get(), cfg.encryption_key)
    all_instances = await store.list_all()
    # Filter instances associated with this agent
    agent_instances = [i for i in all_instances if i.agent_id == agent_id]
    return {
        "agent_id": str(agent_id),
        "instances": [
            {"id": str(i.id), "name": i.name, "channel_type": i.channel_type, "enabled": i.enabled}
            for i in agent_instances
        ],
    }


@router.get("/{user_id}/files", dependencies=[Depends(authenticate)])
async def list_instance_files(agent_id: UUID, user_id: str) -> dict[str, Any]:
    """GET /v1/agents/{id}/instances/{userID}/files — list per-user context files.

    Mirrors Go handleGetInstanceFiles.
    """
    from pyclaw.store.pg.agents import PGAgentStore
    store = PGAgentStore(db_module.get())
    files = await store.list_user_context_files(agent_id, user_id)
    return {"agent_id": str(agent_id), "user_id": user_id, "files": files or []}


@router.put("/{user_id}/files/{file_name}", dependencies=[Depends(authenticate)])
async def set_instance_file(
    agent_id: UUID, user_id: str, file_name: str, request: Request
) -> dict[str, Any]:
    """PUT /v1/agents/{id}/instances/{userID}/files/{fileName} — set a user context file.

    Mirrors Go handleSetInstanceFile.
    """
    import os
    body = await request.json()
    content = str(body.get("content") or "")
    # Security: prevent path traversal in file_name
    safe_name = os.path.basename(file_name)
    if not safe_name or ".." in safe_name:
        raise HTTPException(status_code=400, detail={"error": "invalid file name"})
    from pyclaw.store.pg.agents import PGAgentStore
    store = PGAgentStore(db_module.get())
    await store.set_user_context_file(agent_id, user_id, safe_name, content)
    return {"agent_id": str(agent_id), "user_id": user_id, "file": safe_name, "updated": True}


@router.patch("/{user_id}/metadata", dependencies=[Depends(authenticate)])
async def update_instance_metadata(
    agent_id: UUID, user_id: str, request: Request
) -> dict[str, Any]:
    """PATCH /v1/agents/{id}/instances/{userID}/metadata — update per-user metadata.

    Mirrors Go handleUpdateInstanceMetadata.
    """
    body = await request.json()
    from pyclaw.store.pg.sessions import PGSessionStore
    store = PGSessionStore(db_module.get())
    await store.update_user_metadata(agent_id, user_id, body)
    return {"agent_id": str(agent_id), "user_id": user_id, "updated": True}

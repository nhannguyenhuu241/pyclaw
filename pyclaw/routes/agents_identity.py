"""Agent identity endpoints — /v1/agents/{id}/identity

Mirrors Go's internal/http/agents_identity.go.
GET/PUT SOUL.md and IDENTITY.md for an agent.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse

from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/agents/{agent_id}/identity", tags=["agents-identity"])


async def _get_workspace(agent_id: UUID) -> Path:
    from pyclaw.store.pg.agents import PGAgentStore
    store = PGAgentStore(db_module.get())
    agent = await store.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})
    return Path(agent.workspace or "~/.goclaw/workspace").expanduser()


@router.get("", dependencies=[Depends(authenticate)])
async def get_identity(agent_id: UUID) -> dict[str, Any]:
    """Get agent's SOUL.md and IDENTITY.md."""
    workspace = await _get_workspace(agent_id)
    soul = (workspace / "SOUL.md").read_text() if (workspace / "SOUL.md").exists() else ""
    identity = (workspace / "IDENTITY.md").read_text() if (workspace / "IDENTITY.md").exists() else ""
    return {"agent_id": str(agent_id), "soul": soul, "identity": identity}


@router.put("", dependencies=[Depends(authenticate)])
async def update_identity(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Update agent's SOUL.md and/or IDENTITY.md."""
    body = await request.json()
    workspace = await _get_workspace(agent_id)
    workspace.mkdir(parents=True, exist_ok=True)
    updated = []
    if body.get("soul") is not None:
        (workspace / "SOUL.md").write_text(str(body["soul"]), encoding="utf-8")
        updated.append("SOUL.md")
    if body.get("identity") is not None:
        (workspace / "IDENTITY.md").write_text(str(body["identity"]), encoding="utf-8")
        updated.append("IDENTITY.md")
    return {"agent_id": str(agent_id), "updated": updated}


@router.get("/soul", dependencies=[Depends(authenticate)])
async def get_soul(agent_id: UUID) -> Any:
    workspace = await _get_workspace(agent_id)
    path = workspace / "SOUL.md"
    if not path.exists():
        raise HTTPException(status_code=404, detail={"error": "SOUL.md not found"})
    return PlainTextResponse(path.read_text(encoding="utf-8"))


@router.get("/identity-doc", dependencies=[Depends(authenticate)])
async def get_identity_doc(agent_id: UUID) -> Any:
    workspace = await _get_workspace(agent_id)
    path = workspace / "IDENTITY.md"
    if not path.exists():
        raise HTTPException(status_code=404, detail={"error": "IDENTITY.md not found"})
    return PlainTextResponse(path.read_text(encoding="utf-8"))

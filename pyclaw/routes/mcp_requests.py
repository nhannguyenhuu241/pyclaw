"""MCP access requests endpoint — /v1/mcp/requests

Mirrors Go's internal/http/mcp_requests.go.
Manage MCP server access requests (agent requesting access to MCP server).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/mcp/requests", tags=["mcp-requests"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_requests() -> dict[str, Any]:
    """List pending MCP access requests."""
    try:
        rows = await db_module.get().fetch(
            "SELECT id, server_id, agent_id, scope, status, created_at FROM mcp_access_requests ORDER BY created_at DESC LIMIT 50"
        )
        return {"requests": [dict(r) for r in rows]}
    except Exception:
        return {"requests": []}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_request(request: Request) -> dict[str, Any]:
    """Create an MCP server access request."""
    body = await request.json()
    server_id = str(body.get("server_id") or body.get("serverId") or "")
    scope = str(body.get("scope") or "agent")
    agent_id = str(body.get("agent_id") or body.get("agentId") or "")
    if not server_id:
        raise HTTPException(status_code=400, detail={"error": "server_id required"})
    req_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    try:
        await db_module.get().execute(
            "INSERT INTO mcp_access_requests (id, server_id, agent_id, scope, status, created_at) VALUES ($1,$2,$3,$4,'pending',$5) ON CONFLICT DO NOTHING",
            req_id, uuid.UUID(server_id) if server_id else None,
            uuid.UUID(agent_id) if agent_id else None, scope, now,
        )
    except Exception:
        pass
    return {"id": str(req_id), "server_id": server_id, "scope": scope, "status": "pending"}


@router.put("/{request_id}", dependencies=[Depends(authenticate)])
async def update_request(request_id: UUID, request: Request) -> dict[str, Any]:
    """Approve or deny an MCP access request."""
    body = await request.json()
    status = str(body.get("status") or "")
    if status not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail={"error": "status must be approved or denied"})
    try:
        await db_module.get().execute(
            "UPDATE mcp_access_requests SET status = $1 WHERE id = $2",
            status, request_id,
        )
    except Exception:
        pass
    return {"id": str(request_id), "status": status}

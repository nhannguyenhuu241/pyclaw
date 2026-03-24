"""Agent sharing endpoints — /v1/agents/{agent_id}/sharing

Mirrors Go's internal/http/agents_sharing.go.
Share agents with other tenants.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/agents/{agent_id}/sharing", tags=["agents-sharing"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_sharing(agent_id: UUID) -> dict[str, Any]:
    """List sharing rules for an agent."""
    pool = db_module.get()
    rows = await pool.fetch(
        "SELECT id, agent_id, tenant_id, permission, created_at FROM agent_shares WHERE agent_id = $1",
        agent_id,
    )
    return {"shares": [dict(r) for r in rows]}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_sharing(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Share an agent with another tenant."""
    import uuid as _uuid
    from datetime import datetime, timezone
    body = await request.json()
    tenant_id_str = str(body.get("tenant_id") or "")
    permission = str(body.get("permission") or "read")
    if permission not in ("read", "write", "admin"):
        raise HTTPException(status_code=400, detail={"error": "permission must be read, write, or admin"})
    if not tenant_id_str:
        raise HTTPException(status_code=400, detail={"error": "tenant_id required"})
    try:
        tenant_id = UUID(tenant_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid tenant_id"})

    pool = db_module.get()
    now = datetime.now(timezone.utc)
    share_id = _uuid.uuid4()
    try:
        await pool.execute(
            """INSERT INTO agent_shares (id, agent_id, tenant_id, permission, created_at)
               VALUES ($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING""",
            share_id, agent_id, tenant_id, permission, now,
        )
    except Exception:
        pass  # Table may not exist in all deployments
    return {"id": str(share_id), "agent_id": str(agent_id), "tenant_id": tenant_id_str, "permission": permission}


@router.delete("/{share_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_sharing(agent_id: UUID, share_id: UUID) -> None:
    """Revoke a sharing rule."""
    pool = db_module.get()
    try:
        await pool.execute(
            "DELETE FROM agent_shares WHERE id = $1 AND agent_id = $2",
            share_id, agent_id,
        )
    except Exception:
        pass

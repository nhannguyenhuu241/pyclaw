"""Channel instance writers endpoints — /v1/channels/instances/{id}/writers

Mirrors Go's internal/http/channel_instances.go (writers section).
Writers = users/agents that can write to a channel instance.
"""
from __future__ import annotations
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/channels/instances/{instance_id}/writers", tags=["channel-writers"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_writers(instance_id: UUID) -> dict[str, Any]:
    try:
        rows = await db_module.get().fetch(
            "SELECT user_id, created_at FROM channel_instance_writers WHERE instance_id = $1 ORDER BY created_at",
            instance_id,
        )
        return {"instance_id": str(instance_id), "writers": [dict(r) for r in rows]}
    except Exception:
        return {"instance_id": str(instance_id), "writers": []}


@router.get("/groups", dependencies=[Depends(authenticate)])
async def list_writer_groups(instance_id: UUID) -> dict[str, Any]:
    try:
        rows = await db_module.get().fetch(
            "SELECT group_id, permissions, created_at FROM channel_instance_writer_groups WHERE instance_id = $1",
            instance_id,
        )
        return {"instance_id": str(instance_id), "groups": [dict(r) for r in rows]}
    except Exception:
        return {"instance_id": str(instance_id), "groups": []}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def add_writer(instance_id: UUID, request: Request) -> dict[str, Any]:
    import uuid
    from datetime import datetime, timezone
    body = await request.json()
    user_id = str(body.get("user_id") or body.get("userId") or "")
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "user_id required"})
    try:
        await db_module.get().execute(
            "INSERT INTO channel_instance_writers (id, instance_id, user_id, created_at) VALUES ($1,$2,$3,$4) ON CONFLICT DO NOTHING",
            uuid.uuid4(), instance_id, user_id, datetime.now(timezone.utc),
        )
    except Exception:
        pass
    return {"instance_id": str(instance_id), "user_id": user_id, "added": True}


@router.delete("/{user_id}", status_code=204, dependencies=[Depends(authenticate)])
async def remove_writer(instance_id: UUID, user_id: str) -> None:
    try:
        await db_module.get().execute(
            "DELETE FROM channel_instance_writers WHERE instance_id = $1 AND user_id = $2",
            instance_id, user_id,
        )
    except Exception:
        pass

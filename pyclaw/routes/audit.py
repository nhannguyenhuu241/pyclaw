"""Audit log endpoints — /v1/audit"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.activity import PGActivityStore

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_audit_logs(request: Request) -> dict[str, Any]:
    params = request.query_params
    limit = int(params.get("limit") or 50)
    offset = int(params.get("offset") or 0)
    store = PGActivityStore(db_module.get())
    logs = await store.list(
        actor_type=str(params.get("actorType") or ""),
        actor_id=str(params.get("actorId") or ""),
        action=str(params.get("action") or ""),
        entity_type=str(params.get("entityType") or ""),
        entity_id=str(params.get("entityId") or ""),
        limit=limit,
        offset=offset,
    )
    return {"logs": [l.model_dump(mode="json") for l in logs]}

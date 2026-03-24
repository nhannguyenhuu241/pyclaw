"""Activity feed endpoint — /v1/activity

Mirrors Go's internal/http/activity.go.
Read-only activity/event feed.
"""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/activity", tags=["activity"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_activity(request: Request) -> dict[str, Any]:
    params = request.query_params
    limit = int(params.get("limit") or 50)
    offset = int(params.get("offset") or 0)
    from pyclaw.store.pg.activity import PGActivityStore
    store = PGActivityStore(db_module.get())
    logs = await store.list(limit=limit, offset=offset)
    return {"activities": [l.model_dump(mode="json") for l in logs], "limit": limit, "offset": offset}

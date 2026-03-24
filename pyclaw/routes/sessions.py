"""Sessions endpoints — /v1/sessions"""
from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.sessions import PGSessionStore

router = APIRouter(prefix="/v1/sessions", tags=["sessions"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_sessions(
    agent_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    aid: Optional[UUID] = None
    if agent_id:
        try:
            aid = UUID(agent_id)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail={"error": "invalid agent_id"})

    store = PGSessionStore(db_module.get())
    sessions = await store.list(agent_id=aid, user_id=user_id, limit=limit, offset=offset)
    return {"sessions": [s.model_dump(mode="json") for s in sessions]}

"""Skills endpoints — /v1/skills"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.skills import PGSkillStore

router = APIRouter(prefix="/v1/skills", tags=["skills"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_skills(
    visibility: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    user_id = context.get_user_id()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail={"error": "X-GoClaw-User-Id header required"})

    store = PGSkillStore(db_module.get())
    skills = await store.list(owner_id=user_id, visibility=visibility, limit=limit, offset=offset)
    return {"skills": [s.model_dump(mode="json") for s in skills]}

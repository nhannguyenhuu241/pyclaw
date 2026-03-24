"""Trace endpoints — /v1/traces"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.tracing import PGTraceStore

router = APIRouter(prefix="/v1/traces", tags=["traces"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_traces(request: Request) -> dict[str, Any]:
    params = request.query_params
    limit = int(params.get("limit") or 50)
    offset = int(params.get("offset") or 0)
    session_key = str(params.get("sessionKey") or "")
    agent_id_str = str(params.get("agentId") or "")
    agent_id = None
    if agent_id_str:
        try:
            agent_id = UUID(agent_id_str)
        except ValueError:
            pass
    store = PGTraceStore(db_module.get())
    traces = await store.list(agent_id=agent_id, session_key=session_key, limit=limit, offset=offset)
    return {"traces": [t.model_dump(mode="json") for t in traces]}

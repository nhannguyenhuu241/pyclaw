"""Memory endpoints — /v1/agents/{agent_id}/memory"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.memory import PGMemoryStore

router = APIRouter(prefix="/v1/agents/{agent_id}/memory", tags=["memory"])


def _store():
    return PGMemoryStore(db_module.get())


@router.get("/documents", dependencies=[Depends(authenticate)])
async def list_documents(agent_id: UUID) -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id()
    docs = await _store().list_documents(agent_id, user_id)
    return {"documents": [
        {"id": str(d.id), "path": d.path, "hash": d.hash,
         "created_at": d.created_at.isoformat() if d.created_at else None}
        for d in docs
    ]}


@router.post("/documents", status_code=201, dependencies=[Depends(authenticate)])
async def upsert_document(agent_id: UUID, request: Request) -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id()
    body = await request.json()
    path = str(body.get("path") or "")
    content = str(body.get("content") or "")
    if not path or not content:
        raise HTTPException(status_code=400, detail={"error": "path and content required"})
    doc = await _store().upsert_document(agent_id, user_id, path, content)
    return {"id": str(doc.id), "path": doc.path, "hash": doc.hash}


@router.delete("/documents", status_code=204, dependencies=[Depends(authenticate)])
async def delete_document(agent_id: UUID, request: Request) -> None:
    from pyclaw import context
    user_id = context.get_user_id()
    params = request.query_params
    path = str(params.get("path") or "")
    if not path:
        raise HTTPException(status_code=400, detail={"error": "path required"})
    await _store().delete_document(agent_id, user_id, path)


@router.get("/search", dependencies=[Depends(authenticate)])
async def search_memory(agent_id: UUID, request: Request) -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id()
    q = str(request.query_params.get("q") or "")
    limit = int(request.query_params.get("limit") or 6)
    if not q:
        raise HTTPException(status_code=400, detail={"error": "q required"})
    chunks = await _store().search_text(agent_id, user_id, q, limit=limit)
    return {"chunks": [
        {"path": c.path, "text": c.text, "score": c.score,
         "start_line": c.start_line, "end_line": c.end_line}
        for c in chunks
    ]}

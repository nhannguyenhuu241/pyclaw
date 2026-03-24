"""Agent context files endpoints — /v1/agents/{id}/context-files

Mirrors Go's internal/http/agents_instances.go pattern.
CRUD for agent-level and user-level context files.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/agents/{agent_id}/context-files", tags=["agent-context"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_context_files(agent_id: UUID) -> dict[str, Any]:
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    files = await PGAgentBatchStore(db_module.get()).list_context_files(agent_id)
    return {"files": files, "agent_id": str(agent_id)}


@router.put("/{file_name:path}", dependencies=[Depends(authenticate)])
async def set_context_file(agent_id: UUID, file_name: str, request: Request) -> dict[str, Any]:
    body = await request.body()
    content = body.decode("utf-8", errors="replace")
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    await PGAgentBatchStore(db_module.get()).set_context_file(agent_id, file_name, content)
    return {"saved": True, "file_name": file_name, "size": len(content)}


@router.delete("/{file_name:path}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_context_file(agent_id: UUID, file_name: str) -> None:
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    await PGAgentBatchStore(db_module.get()).delete_context_file(agent_id, file_name)


# User-level context files
@router.get("/user/{user_id}", dependencies=[Depends(authenticate)])
async def list_user_context_files(agent_id: UUID, user_id: str) -> dict[str, Any]:
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    files = await PGAgentBatchStore(db_module.get()).list_user_context_files(agent_id, user_id)
    return {"files": files, "agent_id": str(agent_id), "user_id": user_id}


@router.put("/user/{user_id}/{file_name:path}", dependencies=[Depends(authenticate)])
async def set_user_context_file(
    agent_id: UUID, user_id: str, file_name: str, request: Request
) -> dict[str, Any]:
    body = await request.body()
    content = body.decode("utf-8", errors="replace")
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    await PGAgentBatchStore(db_module.get()).set_user_context_file(agent_id, user_id, file_name, content)
    return {"saved": True, "file_name": file_name}

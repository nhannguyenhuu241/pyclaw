"""MCP server endpoints — /v1/mcp"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.store.models import MCPServerData
from pyclaw.store.pg.mcp_servers import PGMCPServerStore

router = APIRouter(prefix="/v1/mcp", tags=["mcp"])


def _store():
    cfg = get_config()
    return PGMCPServerStore(db_module.get(), cfg.encryption_key)


@router.get("/servers", dependencies=[Depends(authenticate)])
async def list_servers() -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id() or ""
    servers = await _store().list(owner_id=user_id)
    return {"servers": [s.model_dump(mode="json") for s in servers]}


@router.get("/servers/{server_id}", dependencies=[Depends(authenticate)])
async def get_server(server_id: UUID) -> dict[str, Any]:
    s = await _store().get(server_id)
    if not s:
        raise HTTPException(status_code=404, detail={"error": "server not found"})
    return s.model_dump(mode="json")


@router.post("/servers", status_code=201, dependencies=[Depends(authenticate)])
async def create_server(request: Request) -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id() or ""
    body = await request.json()
    name = str(body.get("name") or "")
    if not name:
        raise HTTPException(status_code=400, detail={"error": "name required"})
    server = MCPServerData(
        name=name,
        display_name=str(body.get("displayName") or ""),
        transport=str(body.get("transport") or "stdio"),
        command=body.get("command"),
        url=str(body.get("url") or ""),
        env=body.get("env"),
        headers=body.get("headers"),
        enabled=bool(body.get("enabled", True)),
        owner_id=user_id,
    )
    created = await _store().create(server)
    return created.model_dump(mode="json")


@router.put("/servers/{server_id}", dependencies=[Depends(authenticate)])
async def update_server(server_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    await _store().update(server_id, body)
    return {"updated": True}


@router.delete("/servers/{server_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_server(server_id: UUID) -> None:
    await _store().delete(server_id)


@router.post("/servers/{server_id}/grants", status_code=201, dependencies=[Depends(authenticate)])
async def grant_access(server_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    agent_id_str = str(body.get("agentId") or "")
    if not agent_id_str:
        raise HTTPException(status_code=400, detail={"error": "agentId required"})
    try:
        agent_id = UUID(agent_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid agentId"})
    await _store().grant_access(server_id, agent_id)
    return {"granted": True}


@router.delete("/servers/{server_id}/grants/{agent_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_access(server_id: UUID, agent_id: UUID) -> None:
    await _store().revoke_access(server_id, agent_id)

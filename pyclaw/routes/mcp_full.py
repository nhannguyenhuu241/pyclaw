"""MCP full endpoints — tools, grants, user credentials.

Mirrors Go's internal/http/mcp_tools.go + mcp_grants.go + mcp_user_credentials.go.
"""
from __future__ import annotations
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/mcp", tags=["mcp-full"])


def _store():
    from pyclaw.store.pg.mcp_servers import PGMCPServerStore
    cfg = get_config()
    return PGMCPServerStore(db_module.get(), cfg.encryption_key)


# ── MCP server tools ──────────────────────────────────────────────────────────

@router.get("/servers/{server_id}/tools", dependencies=[Depends(authenticate)])
async def list_server_tools(server_id: UUID) -> dict[str, Any]:
    """List tools available from an MCP server."""
    server = await _store().get(server_id)
    if not server:
        raise HTTPException(status_code=404, detail={"error": "server not found"})
    from pyclaw.mcp.bridge import MCPBridge
    bridge = MCPBridge()
    if server.command:
        bridge.add_stdio(server.name, server.command, server.env)
    elif server.url:
        bridge.add_http(server.name, server.url, server.headers)
    try:
        await bridge.start_all()
        tools = bridge.available_tools()
        await bridge.stop_all()
        return {"server_id": str(server_id), "tools": [{"name": t.name, "description": t.description} for t in tools]}
    except Exception as exc:
        return {"server_id": str(server_id), "tools": [], "error": str(exc)}


@router.post("/servers/test", dependencies=[Depends(authenticate)])
async def test_mcp_connection(request: Request) -> dict[str, Any]:
    """Test connectivity to an MCP server."""
    body = await request.json()
    url = str(body.get("url") or "")
    command = body.get("command")
    if not url and not command:
        raise HTTPException(status_code=400, detail={"error": "url or command required"})
    try:
        from pyclaw.mcp.bridge import MCPBridge
        bridge = MCPBridge()
        if command:
            bridge.add_stdio("test", command)
        else:
            bridge.add_http("test", url)
        await bridge.start_all()
        tools = bridge.available_tools()
        await bridge.stop_all()
        return {"ok": True, "tool_count": len(tools)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ── MCP grants ────────────────────────────────────────────────────────────────

@router.get("/servers/{server_id}/grants", dependencies=[Depends(authenticate)])
async def list_server_grants(server_id: UUID) -> dict[str, Any]:
    """List all grants for an MCP server."""
    try:
        rows = await db_module.get().fetch(
            "SELECT agent_id, created_at FROM mcp_server_grants WHERE server_id = $1 ORDER BY created_at",
            server_id,
        )
        return {"server_id": str(server_id), "grants": [dict(r) for r in rows]}
    except Exception:
        return {"server_id": str(server_id), "grants": []}


@router.delete("/servers/{server_id}/grants/agent/{agent_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_agent_grant(server_id: UUID, agent_id: UUID) -> None:
    await _store().revoke_access(server_id, agent_id)


@router.post("/servers/{server_id}/grants/user", status_code=201, dependencies=[Depends(authenticate)])
async def grant_user_access(server_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    user_id = str(body.get("user_id") or body.get("userId") or "")
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "user_id required"})
    creds = body.get("credentials") or {}
    await _store().set_user_creds(server_id, user_id, creds)
    return {"server_id": str(server_id), "user_id": user_id, "granted": True}


@router.delete("/servers/{server_id}/grants/user/{user_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_user_grant(server_id: UUID, user_id: str) -> None:
    try:
        await db_module.get().execute(
            "DELETE FROM mcp_user_credentials WHERE server_id = $1 AND user_id = $2",
            server_id, user_id,
        )
    except Exception:
        pass


@router.get("/grants/agent/{agent_id}", dependencies=[Depends(authenticate)])
async def list_agent_grants(agent_id: UUID) -> dict[str, Any]:
    """List all MCP servers an agent has access to."""
    servers = await _store().list_for_agent(agent_id)
    return {"agent_id": str(agent_id), "servers": [s.model_dump(mode="json") for s in servers]}


# ── User credentials ──────────────────────────────────────────────────────────

@router.get("/servers/{server_id}/user-credentials", dependencies=[Depends(authenticate)])
async def get_user_credentials(server_id: UUID, request: Request) -> dict[str, Any]:
    from pyclaw import context as ctx_module
    user_id = ctx_module.get_user_id() or str(request.query_params.get("user_id") or "")
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "user_id required"})
    creds = await _store().get_user_creds(server_id, user_id)
    return {"server_id": str(server_id), "user_id": user_id, "has_credentials": creds is not None}


@router.put("/servers/{server_id}/user-credentials", dependencies=[Depends(authenticate)])
async def set_user_credentials(server_id: UUID, request: Request) -> dict[str, Any]:
    from pyclaw import context as ctx_module
    body = await request.json()
    user_id = ctx_module.get_user_id() or str(body.get("user_id") or "")
    creds = body.get("credentials") or {}
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "user_id required"})
    await _store().set_user_creds(server_id, user_id, creds)
    return {"server_id": str(server_id), "user_id": user_id, "saved": True}


@router.delete("/servers/{server_id}/user-credentials", status_code=204, dependencies=[Depends(authenticate)])
async def delete_user_credentials(server_id: UUID, request: Request) -> None:
    from pyclaw import context as ctx_module
    user_id = ctx_module.get_user_id() or ""
    if user_id:
        try:
            await db_module.get().execute(
                "DELETE FROM mcp_user_credentials WHERE server_id = $1 AND user_id = $2",
                server_id, user_id,
            )
        except Exception:
            pass


# ── MCP requests review ───────────────────────────────────────────────────────

@router.post("/requests/{request_id}/review", dependencies=[Depends(authenticate)])
async def review_mcp_request(request_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    status = str(body.get("status") or "")
    if status not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail={"error": "status must be approved or denied"})
    try:
        await db_module.get().execute(
            "UPDATE mcp_access_requests SET status = $1 WHERE id = $2",
            status, request_id,
        )
    except Exception:
        pass
    return {"request_id": str(request_id), "status": status}


# ── POST /v1/mcp/servers/{id}/grants/agent ────────────────────────────────────

@router.post("/servers/{server_id}/grants/agent", status_code=201, dependencies=[Depends(authenticate)])
async def grant_mcp_server_to_agent(server_id: UUID, request: Request) -> dict[str, Any]:
    """POST /v1/mcp/servers/{id}/grants/agent — grant MCP server to an agent.

    Mirrors Go MCPHandler.handleGrantAgent.
    """
    from pyclaw import context as _ctx
    from uuid import UUID as _UUID
    body = await request.json()
    agent_id_str = str(body.get("agent_id") or "")
    if not agent_id_str:
        raise HTTPException(status_code=400, detail={"error": "agent_id is required"})
    try:
        agent_id = _UUID(agent_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid agent_id"})

    tool_allow = body.get("tool_allow")
    tool_deny = body.get("tool_deny")
    import json
    await db_module.get().execute(
        """
        INSERT INTO mcp_agent_grants (server_id, agent_id, enabled, tool_allow, tool_deny, granted_by)
        VALUES ($1, $2, true, $3, $4, $5)
        ON CONFLICT (server_id, agent_id) DO UPDATE
          SET enabled = true, tool_allow = $3, tool_deny = $4, granted_by = $5
        """,
        server_id, agent_id,
        json.dumps(tool_allow) if tool_allow is not None else None,
        json.dumps(tool_deny) if tool_deny is not None else None,
        _ctx.get_user_id() or "",
    )
    return {"status": "granted", "server_id": str(server_id), "agent_id": str(agent_id)}

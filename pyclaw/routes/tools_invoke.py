"""Tools invoke + builtin list endpoints.

Mirrors Go internal/http/tools_invoke.go + builtin_tools.go (list).
POST /v1/tools/invoke — direct tool invocation
GET /v1/tools/builtin — list all builtin tool configs
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(tags=["tools"])


@router.get("/v1/tools/builtin", dependencies=[Depends(authenticate)])
async def list_builtin_tools() -> dict[str, Any]:
    """GET /v1/tools/builtin — list all builtin tools with configs.

    Mirrors Go BuiltinToolsHandler.handleList.
    """
    from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
    store = PGBuiltinToolStore(db_module.get())
    tools = await store.list_all()
    return {"tools": [t.model_dump(mode="json") for t in tools]}


@router.post("/v1/tools/invoke", dependencies=[Depends(authenticate)])
async def invoke_tool(request: Request) -> dict[str, Any]:
    """POST /v1/tools/invoke — directly invoke a registered tool.

    Mirrors Go ToolsInvokeHandler.ServeHTTP.
    Body: {tool, args, sessionKey?, agentId?, dryRun?}
    """
    body = await request.json()
    tool_name = str(body.get("tool") or "")
    args = body.get("args") or {}
    dry_run = bool(body.get("dryRun", False))
    session_key = str(body.get("sessionKey") or "")
    agent_id = str(body.get("agentId") or "")

    if not tool_name:
        raise HTTPException(status_code=400, detail={"error": "tool is required"})

    if dry_run:
        return {"dry_run": True, "tool": tool_name, "args": args}

    # Dynamic dispatch via tool registry
    try:
        from pyclaw.tools.registry import get_registry
        registry = get_registry()
        tool = registry.get(tool_name)
        if tool is None:
            raise HTTPException(status_code=404, detail={"error": f"tool not found: {tool_name}"})
        result = await tool.execute(args)
        return {"tool": tool_name, "result": result}
    except HTTPException:
        raise
    except Exception as exc:
        return {"tool": tool_name, "error": str(exc), "ok": False}

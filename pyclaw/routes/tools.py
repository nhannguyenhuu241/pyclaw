"""Builtin tools endpoints — /v1/tools

Mirrors Go's internal/http/builtin_tools.go + tools_invoke.go.
List registered tools + invoke by name via HTTP.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/tools", tags=["tools"])


def _get_registry():
    from pyclaw.tools.builtin import build_default_registry
    from pyclaw import db as db_module
    cfg = get_config()
    try:
        pool = db_module.get()
    except RuntimeError:
        pool = None
    return build_default_registry(
        workspace="~/.goclaw/workspace",
        pool=pool,
        encryption_key=cfg.encryption_key if pool else "",
    )


@router.get("", dependencies=[Depends(authenticate)])
async def list_tools() -> dict[str, Any]:
    """List all registered builtin tools."""
    registry = _get_registry()
    tools = []
    for name in registry.names():
        tool = registry.get(name)
        if tool:
            tools.append({
                "name": tool.tool_name(),
                "description": tool.tool_description(),
                "schema": tool.tool_schema(),
            })
    return {"tools": tools, "count": len(tools)}


@router.post("/{tool_name}/invoke", dependencies=[Depends(authenticate)])
async def invoke_tool(tool_name: str, request: Request) -> dict[str, Any]:
    """Invoke a registered tool by name with JSON arguments."""
    from pyclaw import context as ctx_module
    body = await request.json()
    arguments = body.get("arguments") or {}
    # Build tool context from server-side values only — do NOT allow caller to
    # override workspace or agent_id (prevents path traversal via context injection)
    tool_context = {
        "user_id": ctx_module.get_user_id() or "",
        "workspace": "~/.goclaw/workspace",  # always server-side default
    }
    # Only allow safe passthrough fields from caller context
    caller_ctx = body.get("context") or {}
    if isinstance(caller_ctx, dict):
        for safe_key in ("agent_id", "channel", "chat_id"):
            if safe_key in caller_ctx:
                tool_context[safe_key] = str(caller_ctx[safe_key])

    registry = _get_registry()
    tool = registry.get(tool_name)
    if not tool:
        raise HTTPException(status_code=404, detail={"error": f"tool '{tool_name}' not found"})

    try:
        result = await registry.execute(tool_name, arguments, tool_context)
        return {
            "tool": tool_name,
            "content": result.content,
            "is_error": result.is_error,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": str(exc)})

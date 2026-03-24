"""Builtin tools config endpoints — /v1/tools/builtin

Mirrors Go's internal/http/builtin_tools.go.
Per-tool and per-tenant tool configuration.
"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/tools/builtin", tags=["tools-builtin"])


@router.get("/{tool_name}", dependencies=[Depends(authenticate)])
async def get_builtin_tool(tool_name: str) -> dict[str, Any]:
    from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
    tool = await PGBuiltinToolStore(db_module.get()).get(tool_name)
    if not tool:
        # Return default config if not customized
        return {"tool_name": tool_name, "enabled": True, "config": {}}
    return tool.model_dump(mode="json")


@router.put("/{tool_name}", dependencies=[Depends(authenticate)])
async def update_builtin_tool(tool_name: str, request: Request) -> dict[str, Any]:
    from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
    from pyclaw.store.models import BuiltinToolData
    body = await request.json()
    tool = BuiltinToolData(
        tool_name=tool_name,
        enabled=bool(body.get("enabled", True)),
        config=body.get("config"),
        description=str(body.get("description") or ""),
    )
    await PGBuiltinToolStore(db_module.get()).upsert(tool)
    return {"tool_name": tool_name, "updated": True}


@router.put("/{tool_name}/tenant-config", dependencies=[Depends(authenticate)])
async def set_tenant_tool_config(tool_name: str, request: Request) -> dict[str, Any]:
    from pyclaw import context as ctx_module
    from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
    from pyclaw.store.models import BuiltinToolData
    body = await request.json()
    # For now, upsert without tenant_id (tenant isolation TBD)
    tool = BuiltinToolData(tool_name=tool_name, config=body.get("config"))
    await PGBuiltinToolStore(db_module.get()).upsert(tool)
    return {"tool_name": tool_name, "tenant_config_set": True}


@router.delete("/{tool_name}/tenant-config", status_code=204, dependencies=[Depends(authenticate)])
async def delete_tenant_tool_config(tool_name: str) -> None:
    try:
        await db_module.get().execute(
            "DELETE FROM builtin_tool_configs WHERE tool_name = $1 AND tenant_id IS NULL",
            tool_name,
        )
    except Exception:
        pass

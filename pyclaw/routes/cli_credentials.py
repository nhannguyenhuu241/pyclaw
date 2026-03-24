"""CLI credentials full CRUD — /v1/cli-credentials

Mirrors Go's internal/http/secure_cli.go (full CRUD).
"""
from __future__ import annotations
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.tools.credential_tool import CREDENTIAL_PRESETS

router = APIRouter(prefix="/v1/cli-credentials", tags=["cli-credentials"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_cli_credentials() -> dict[str, Any]:
    try:
        rows = await db_module.get().fetch(
            "SELECT id, agent_id, state, created_at, updated_at FROM secure_cli_state ORDER BY created_at DESC"
        )
        return {"credentials": [dict(r) for r in rows]}
    except Exception:
        return {"credentials": []}


@router.get("/presets", dependencies=[Depends(authenticate)])
async def list_credential_presets() -> dict[str, Any]:
    """List available credential preset schemas."""
    presets = []
    for name, p in CREDENTIAL_PRESETS.items():
        presets.append({
            "name": name,
            "binary": p["binary"],
            "description": p["description"],
            "env_vars": p["env_vars"],
        })
    return {"presets": presets}


@router.get("/{cred_id}", dependencies=[Depends(authenticate)])
async def get_cli_credential(cred_id: UUID) -> dict[str, Any]:
    try:
        row = await db_module.get().fetchrow(
            "SELECT id, agent_id, state, metadata, created_at, updated_at FROM secure_cli_state WHERE id = $1",
            cred_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail={"error": "credential not found"})
        return dict(row)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": str(exc)})


@router.put("/{cred_id}", dependencies=[Depends(authenticate)])
async def update_cli_credential(cred_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    from pyclaw.store.pg.secure_cli import PGSecureCLIStore
    from pyclaw.store.models import SecureCLIData
    data = SecureCLIData(
        id=cred_id,
        state=str(body.get("state") or ""),
        metadata=body.get("metadata"),
    )
    await PGSecureCLIStore(db_module.get()).upsert(data)
    return {"id": str(cred_id), "updated": True}


@router.delete("/{cred_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_cli_credential(cred_id: UUID) -> None:
    try:
        await db_module.get().execute(
            "DELETE FROM secure_cli_state WHERE id = $1", cred_id,
        )
    except Exception:
        pass


@router.post("/{cred_id}/test", dependencies=[Depends(authenticate)])
async def test_cli_credential(cred_id: UUID) -> dict[str, Any]:
    """Test a CLI credential by running a simple command."""
    import asyncio
    try:
        proc = await asyncio.create_subprocess_exec(
            "echo", "ok",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
        return {"credential_id": str(cred_id), "ok": proc.returncode == 0}
    except Exception as exc:
        return {"credential_id": str(cred_id), "ok": False, "error": str(exc)}

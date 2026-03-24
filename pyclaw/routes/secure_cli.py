"""Secure CLI endpoints — /v1/cli-credentials

Mirrors Go's internal/http/secure_cli.go.
Exchange a pairing code for CLI access credentials.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/cli-credentials", tags=["cli"])


@router.post("", dependencies=[Depends(authenticate)])
async def get_cli_credentials(request: Request) -> dict[str, Any]:
    """Exchange a pairing code for temporary CLI credentials."""
    from pyclaw.store.pg.pairing import PGPairingStore
    from pyclaw import context

    body = await request.json()
    code = str(body.get("code") or "").strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail={"error": "code is required"})

    user_id = context.get_user_id() or ""
    pool = db_module.get()
    cfg = get_config()

    store = PGPairingStore(pool)
    device = await store.approve_pairing(code, approved_by=user_id)
    if not device:
        raise HTTPException(status_code=404, detail={"error": "invalid or expired pairing code"})

    # Return gateway token + WS URL
    ws_host = f"{cfg.gateway.host}:{cfg.gateway.port}"
    return {
        "token": cfg.gateway.token or "",
        "ws_url": f"ws://{ws_host}/ws",
        "http_url": f"http://{ws_host}",
        "paired_at": device.paired_at.isoformat() if device.paired_at else None,
    }

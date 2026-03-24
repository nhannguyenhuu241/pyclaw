"""API Key endpoints — /v1/api-keys"""
from __future__ import annotations

import hashlib
import secrets
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import context, db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.models import APIKeyData
from pyclaw.store.pg.api_keys import PGAPIKeyStore

router = APIRouter(prefix="/v1/api-keys", tags=["api-keys"])


def _store():
    return PGAPIKeyStore(db_module.get())


@router.get("", dependencies=[Depends(authenticate)])
async def list_api_keys() -> dict[str, Any]:
    user_id = context.get_user_id()
    keys = await _store().list(owner_id=user_id or "")
    result = []
    for k in keys:
        d = k.model_dump(mode="json")
        del d["key_hash"]
        result.append(d)
    return {"keys": result}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_api_key(request: Request) -> dict[str, Any]:
    user_id = context.get_user_id()
    body = await request.json()
    name = str(body.get("name") or "")
    if not name:
        raise HTTPException(status_code=400, detail={"error": "name is required"})
    raw_key = "gck_" + secrets.token_urlsafe(32)
    prefix = raw_key[:12]
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    scopes = list(body.get("scopes") or [])
    key = APIKeyData(
        name=name, prefix=prefix, key_hash=key_hash,
        scopes=scopes, owner_id=user_id, created_by=user_id,
    )
    created = await _store().create(key)
    d = created.model_dump(mode="json")
    del d["key_hash"]
    d["key"] = raw_key  # only returned on create
    return d


@router.delete("/{key_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_api_key(key_id: UUID) -> None:
    revoked = await _store().revoke(key_id)
    if not revoked:
        raise HTTPException(status_code=404, detail={"error": "api key not found"})


@router.post("/{key_id}/revoke", dependencies=[Depends(authenticate)])
async def revoke_api_key_post(key_id: UUID) -> dict[str, Any]:
    """POST /v1/api-keys/{id}/revoke — mirrors Go handleRevoke."""
    revoked = await _store().revoke(key_id)
    if not revoked:
        raise HTTPException(status_code=404, detail={"error": "api key not found"})
    return {"revoked": True, "id": str(key_id)}

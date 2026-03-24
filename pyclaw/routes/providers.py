"""LLM Provider endpoints — /v1/providers

Mirrors Go's internal/http/providers.go.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.store.models import LLMProviderData
from pyclaw.store.pg.providers import PGLLMProviderStore

router = APIRouter(prefix="/v1/providers", tags=["providers"])


def _store() -> PGLLMProviderStore:
    cfg = get_config()
    return PGLLMProviderStore(db_module.get(), cfg.encryption_key)


def _safe_dict(p: LLMProviderData) -> dict:
    d = p.model_dump(mode="json")
    if d.get("api_key"):
        d["api_key"] = "***"
    return d


@router.get("", dependencies=[Depends(authenticate)])
async def list_providers() -> dict[str, Any]:
    providers = await _store().list()
    return {"providers": [_safe_dict(p) for p in providers]}


@router.get("/{provider_id}", dependencies=[Depends(authenticate)])
async def get_provider(provider_id: UUID) -> dict[str, Any]:
    p = await _store().get(provider_id)
    if not p:
        raise HTTPException(status_code=404, detail={"error": "provider not found"})
    return _safe_dict(p)


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_provider(request: Request) -> dict[str, Any]:
    body = await request.json()
    provider = LLMProviderData(
        name=body.get("name", ""),
        display_name=body.get("display_name") or body.get("displayName") or "",
        provider_type=body.get("provider_type") or body.get("providerType") or "",
        api_base=body.get("api_base") or body.get("apiBase") or "",
        api_key=body.get("api_key") or body.get("apiKey") or "",
        enabled=bool(body.get("enabled", True)),
        settings=body.get("settings"),
    )
    if not provider.name:
        raise HTTPException(status_code=400, detail={"error": "name is required"})
    created = await _store().create(provider)
    return _safe_dict(created)


@router.put("/{provider_id}", dependencies=[Depends(authenticate)])
async def update_provider(provider_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    # Normalize field names
    updates = {}
    for k, v in body.items():
        updates[k] = v
    if "displayName" in updates:
        updates["display_name"] = updates.pop("displayName")
    if "providerType" in updates:
        updates["provider_type"] = updates.pop("providerType")
    if "apiBase" in updates:
        updates["api_base"] = updates.pop("apiBase")
    if "apiKey" in updates:
        updates["api_key"] = updates.pop("apiKey")
    await _store().update(provider_id, updates)
    return {"updated": True}


@router.delete("/{provider_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_provider(provider_id: UUID) -> None:
    await _store().delete(provider_id)


# verify_provider is implemented in provider_models.py (POST /{provider_id}/verify)
# to avoid duplicate operation ID conflict

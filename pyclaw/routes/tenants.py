"""Tenant endpoints — /v1/tenants"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.models import TenantData
from pyclaw.store.pg.tenants import PGTenantStore

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])


def _store():
    return PGTenantStore(db_module.get())


@router.get("", dependencies=[Depends(authenticate)])
async def list_tenants() -> dict[str, Any]:
    tenants = await _store().list()
    return {"tenants": [t.model_dump(mode="json") for t in tenants]}


@router.get("/{tenant_id}", dependencies=[Depends(authenticate)])
async def get_tenant(tenant_id: UUID) -> dict[str, Any]:
    t = await _store().get(tenant_id)
    if not t:
        raise HTTPException(status_code=404, detail={"error": "tenant not found"})
    return t.model_dump(mode="json")


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_tenant(request: Request) -> dict[str, Any]:
    body = await request.json()
    name = str(body.get("name") or "")
    slug = str(body.get("slug") or "")
    if not name or not slug:
        raise HTTPException(status_code=400, detail={"error": "name and slug required"})
    tenant = TenantData(name=name, slug=slug, settings=body.get("settings"))
    created = await _store().create(tenant)
    return created.model_dump(mode="json")


@router.put("/{tenant_id}", dependencies=[Depends(authenticate)])
async def update_tenant(tenant_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    await _store().update(tenant_id, body)
    return {"updated": True}


@router.get("/{tenant_id}/users", dependencies=[Depends(authenticate)])
async def list_tenant_users(tenant_id: UUID) -> dict[str, Any]:
    users = await _store().list_users(tenant_id)
    return {"users": [u.model_dump(mode="json") for u in users]}


@router.post("/{tenant_id}/users", status_code=201, dependencies=[Depends(authenticate)])
async def add_tenant_user(tenant_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    user_id = str(body.get("userId") or body.get("user_id") or "")
    role = str(body.get("role") or "viewer")
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "userId required"})
    await _store().add_user(tenant_id, user_id, role)
    return {"added": True}


@router.delete("/{tenant_id}/users/{user_id}", status_code=204, dependencies=[Depends(authenticate)])
async def remove_tenant_user(tenant_id: UUID, user_id: str) -> None:
    await _store().remove_user(tenant_id, user_id)


# ── Tenant cache invalidation ─────────────────────────────────────────────────

@router.delete("/{tenant_id}/cache", status_code=204, dependencies=[Depends(authenticate)])
async def clear_tenant_cache(tenant_id: UUID) -> None:
    """DELETE /v1/tenants/{id}/cache — invalidate in-memory cache for a tenant.

    Mirrors Go tenant cache invalidation endpoint.
    In pyclaw there is no long-lived tenant cache, so this is a no-op success.
    """
    pass  # No persistent cache in pyclaw — respond 204 OK


@router.get("/{tenant_id}/cache", dependencies=[Depends(authenticate)])
async def get_tenant_cache_status(tenant_id: UUID) -> dict:
    """GET /v1/tenants/{id}/cache — get cache status for a tenant."""
    return {"tenant_id": str(tenant_id), "cached": False, "entries": 0}


# ── PATCH /v1/tenants/{id} ────────────────────────────────────────────────────

@router.patch("/{tenant_id}", dependencies=[Depends(authenticate)])
async def patch_tenant(tenant_id: UUID, request: Request) -> dict:
    """PATCH /v1/tenants/{id} — partial update a tenant.

    Mirrors Go handlePatchTenant.
    """
    from typing import Any
    body = await request.json()
    if not body:
        raise HTTPException(status_code=400, detail={"error": "no updates provided"})
    # Allowlist updatable fields
    allowed = {"display_name", "slug", "settings", "metadata"}
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        raise HTTPException(status_code=400, detail={"error": "no valid fields to update"})
    await _store().update(tenant_id, updates)
    return {"updated": True}

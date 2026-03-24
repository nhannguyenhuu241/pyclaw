"""Contact merge/unmerge/resolve endpoints.

Mirrors Go's internal/http/contact_merge_handlers.go.
"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/contacts", tags=["contacts"])


@router.post("/merge", dependencies=[Depends(authenticate)])
async def merge_contacts(request: Request) -> dict[str, Any]:
    """Merge multiple contacts into a tenant user."""
    body = await request.json()
    contact_ids = body.get("contact_ids") or []
    tenant_user_id = str(body.get("tenant_user_id") or "")
    if not contact_ids:
        raise HTTPException(status_code=400, detail={"error": "contact_ids required"})
    # Mark contacts as merged in DB
    try:
        import uuid
        for cid in contact_ids:
            await db_module.get().execute(
                "UPDATE channel_contacts SET merged_to = $1 WHERE id = $2",
                uuid.UUID(tenant_user_id) if tenant_user_id else None,
                uuid.UUID(str(cid)),
            )
    except Exception:
        pass
    return {"merged": True, "count": len(contact_ids), "tenant_user_id": tenant_user_id}


@router.post("/unmerge", dependencies=[Depends(authenticate)])
async def unmerge_contacts(request: Request) -> dict[str, Any]:
    """Unmerge contacts from a tenant user."""
    body = await request.json()
    contact_ids = body.get("contact_ids") or []
    try:
        import uuid
        for cid in contact_ids:
            await db_module.get().execute(
                "UPDATE channel_contacts SET merged_to = NULL WHERE id = $1",
                uuid.UUID(str(cid)),
            )
    except Exception:
        pass
    return {"unmerged": True, "count": len(contact_ids)}


@router.get("/merged/{tenant_user_id}", dependencies=[Depends(authenticate)])
async def get_merged_contacts(tenant_user_id: str) -> dict[str, Any]:
    """Get all contacts merged into a tenant user."""
    try:
        import uuid
        rows = await db_module.get().fetch(
            "SELECT id, sender_id, channel_type, display_name FROM channel_contacts WHERE merged_to = $1",
            uuid.UUID(tenant_user_id),
        )
        return {"tenant_user_id": tenant_user_id, "contacts": [dict(r) for r in rows]}
    except Exception:
        return {"tenant_user_id": tenant_user_id, "contacts": []}


@router.get("/resolve", dependencies=[Depends(authenticate)])
async def resolve_contact(request: Request) -> dict[str, Any]:
    """Resolve a contact by sender_id + channel_type."""
    params = request.query_params
    sender_id = str(params.get("sender_id") or "")
    channel_type = str(params.get("channel_type") or "")
    if not sender_id or not channel_type:
        raise HTTPException(status_code=400, detail={"error": "sender_id and channel_type required"})
    from pyclaw.store.pg.contacts import PGContactStore
    contact = await PGContactStore(db_module.get()).get(sender_id, channel_type)
    if not contact:
        raise HTTPException(status_code=404, detail={"error": "contact not found"})
    return contact.model_dump(mode="json")

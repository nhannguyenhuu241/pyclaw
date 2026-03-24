"""Contact endpoints — /v1/contacts"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.models import ContactData
from pyclaw.store.pg.contacts import PGContactStore

router = APIRouter(prefix="/v1/contacts", tags=["contacts"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_contacts() -> dict[str, Any]:
    store = PGContactStore(db_module.get())
    contacts = await store.list()
    return {"contacts": [c.model_dump(mode="json") for c in contacts]}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def upsert_contact(request: Request) -> dict[str, Any]:
    body = await request.json()
    sender_id = str(body.get("senderId") or body.get("sender_id") or "")
    channel_type = str(body.get("channelType") or body.get("channel_type") or "")
    if not sender_id or not channel_type:
        raise HTTPException(status_code=400, detail={"error": "senderId and channelType required"})
    contact = ContactData(
        sender_id=sender_id,
        channel_type=channel_type,
        username=str(body.get("username") or ""),
        display_name=str(body.get("displayName") or body.get("display_name") or ""),
        metadata=body.get("metadata"),
    )
    store = PGContactStore(db_module.get())
    created = await store.upsert(contact)
    return created.model_dump(mode="json")


@router.delete("/{contact_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_contact(contact_id: UUID) -> None:
    store = PGContactStore(db_module.get())
    deleted = await store.delete(contact_id)
    if not deleted:
        raise HTTPException(status_code=404, detail={"error": "contact not found"})

"""Pending messages endpoints — /v1/pending-messages

Mirrors Go's internal/http/pending_messages.go.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.models import PendingMessageData
from pyclaw.store.pg.pending_messages import PGPendingMessageStore

router = APIRouter(prefix="/v1/pending-messages", tags=["pending-messages"])


@router.get("", dependencies=[Depends(authenticate)])
async def list_pending(request: Request) -> dict[str, Any]:
    params = request.query_params
    channel_name = str(params.get("channel") or "")
    history_key = str(params.get("key") or "")
    if not channel_name or not history_key:
        raise HTTPException(status_code=400, detail={"error": "channel and key required"})
    store = PGPendingMessageStore(db_module.get())
    msgs = await store.list_by_key(channel_name, history_key)
    return {"messages": [m.model_dump(mode="json") for m in msgs]}


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def add_pending(request: Request) -> dict[str, Any]:
    body = await request.json()
    msg = PendingMessageData(
        channel_name=str(body.get("channel") or ""),
        history_key=str(body.get("key") or ""),
        sender=str(body.get("sender") or ""),
        sender_id=str(body.get("sender_id") or ""),
        body=str(body.get("body") or ""),
        platform_msg_id=str(body.get("platform_msg_id") or ""),
    )
    if not msg.channel_name or not msg.history_key:
        raise HTTPException(status_code=400, detail={"error": "channel and key required"})
    store = PGPendingMessageStore(db_module.get())
    await store.append_batch([msg])
    return {"added": True}


@router.delete("", status_code=204, dependencies=[Depends(authenticate)])
async def delete_pending(request: Request) -> None:
    params = request.query_params
    channel_name = str(params.get("channel") or "")
    history_key = str(params.get("key") or "")
    if not channel_name or not history_key:
        raise HTTPException(status_code=400, detail={"error": "channel and key required"})
    store = PGPendingMessageStore(db_module.get())
    await store.delete_by_key(channel_name, history_key)

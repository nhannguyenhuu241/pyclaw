"""Channel instance endpoints — /v1/channels/instances"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config
from pyclaw.store.models import ChannelInstanceData
from pyclaw.store.pg.channel_instances import PGChannelInstanceStore

router = APIRouter(prefix="/v1/channels/instances", tags=["channel-instances"])


def _store():
    cfg = get_config()
    return PGChannelInstanceStore(db_module.get(), cfg.encryption_key)


def _safe(inst: ChannelInstanceData) -> dict:
    d = inst.model_dump(mode="json")
    d.pop("credentials", None)
    return d


@router.get("", dependencies=[Depends(authenticate)])
async def list_instances() -> dict[str, Any]:
    instances = await _store().list_all()
    return {"instances": [_safe(i) for i in instances]}


@router.get("/{inst_id}", dependencies=[Depends(authenticate)])
async def get_instance(inst_id: UUID) -> dict[str, Any]:
    inst = await _store().get(inst_id)
    if not inst:
        raise HTTPException(status_code=404, detail={"error": "instance not found"})
    return _safe(inst)


@router.post("", status_code=201, dependencies=[Depends(authenticate)])
async def create_instance(request: Request) -> dict[str, Any]:
    from pyclaw import context
    user_id = context.get_user_id() or ""
    body = await request.json()
    name = str(body.get("name") or "")
    channel_type = str(body.get("channelType") or body.get("channel_type") or "")
    if not name or not channel_type:
        raise HTTPException(status_code=400, detail={"error": "name and channelType required"})
    inst = ChannelInstanceData(
        name=name,
        display_name=str(body.get("displayName") or ""),
        channel_type=channel_type,
        credentials=body.get("credentials"),
        config=body.get("config"),
        enabled=bool(body.get("enabled", True)),
        created_by=user_id,
    )
    await _store().create(inst)
    return _safe(inst)


@router.put("/{inst_id}", dependencies=[Depends(authenticate)])
async def update_instance(inst_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    await _store().update(inst_id, body)
    return {"updated": True}


@router.delete("/{inst_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_instance(inst_id: UUID) -> None:
    await _store().delete(inst_id)

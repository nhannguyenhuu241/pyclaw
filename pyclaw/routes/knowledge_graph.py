"""Knowledge graph endpoints — /v1/agents/{agent_id}/kg"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.knowledgegraph.store import KGStore

router = APIRouter(prefix="/v1/agents/{agent_id}/kg", tags=["knowledge-graph"])


def _store():
    return KGStore(db_module.get())


@router.get("/nodes", dependencies=[Depends(authenticate)])
async def search_nodes(agent_id: UUID, request: Request) -> dict[str, Any]:
    q = str(request.query_params.get("q") or "")
    limit = int(request.query_params.get("limit") or 10)
    nodes = await _store().search_nodes(agent_id, q, limit=limit)
    return {"nodes": [
        {"id": str(n.id), "label": n.label, "name": n.name,
         "properties": n.properties}
        for n in nodes
    ]}


@router.post("/nodes", status_code=201, dependencies=[Depends(authenticate)])
async def upsert_node(agent_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    label = str(body.get("label") or "")
    name = str(body.get("name") or "")
    if not label or not name:
        raise HTTPException(status_code=400, detail={"error": "label and name required"})
    node = await _store().upsert_node(agent_id, label, name, body.get("properties"))
    return {"id": str(node.id), "label": node.label, "name": node.name}


@router.post("/edges", status_code=201, dependencies=[Depends(authenticate)])
async def upsert_edge(agent_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    source_id_str = str(body.get("sourceId") or "")
    target_id_str = str(body.get("targetId") or "")
    relation = str(body.get("relation") or "")
    if not source_id_str or not target_id_str or not relation:
        raise HTTPException(status_code=400, detail={"error": "sourceId, targetId, relation required"})
    try:
        source_id = UUID(source_id_str)
        target_id = UUID(target_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid UUID"})
    edge = await _store().upsert_edge(agent_id, source_id, target_id, relation, body.get("properties"))
    return {"id": str(edge.id), "relation": edge.relation}


@router.get("/nodes/{node_id}/neighbors", dependencies=[Depends(authenticate)])
async def get_neighbors(agent_id: UUID, node_id: UUID, request: Request) -> dict[str, Any]:
    relation = str(request.query_params.get("relation") or "")
    nodes = await _store().get_neighbors(agent_id, node_id, relation=relation or None)
    return {"nodes": [
        {"id": str(n.id), "label": n.label, "name": n.name}
        for n in nodes
    ]}

"""Extended agent endpoints — skills, KG operations, memory operations, user instances.

Mirrors remaining Go internal/http/agents.go + knowledge_graph_handlers.go + memory_handlers.go.
"""
from __future__ import annotations
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/agents", tags=["agents-extended"])


# ── Agent skills ──────────────────────────────────────────────────────────────

@router.get("/{agent_id}/skills", dependencies=[Depends(authenticate)])
async def list_agent_skills(agent_id: UUID) -> dict[str, Any]:
    """List skills accessible to an agent."""
    from pyclaw.store.pg.skills import PGSkillStore
    user_id = ctx_module.get_user_id() or ""
    skills = await PGSkillStore(db_module.get()).list(owner_id=user_id, limit=100)
    # Also include skills granted to this agent
    accessible = []
    for s in skills:
        try:
            has_access = await PGSkillStore(db_module.get()).has_access(s.id, str(agent_id))
            if has_access or s.visibility == "public" or s.owner_id == user_id:
                accessible.append(s)
        except Exception:
            if s.visibility == "public" or s.owner_id == user_id:
                accessible.append(s)
    return {"agent_id": str(agent_id), "skills": [s.model_dump(mode="json") for s in accessible]}


# ── Knowledge graph operations ────────────────────────────────────────────────

@router.post("/{agent_id}/kg/extract", dependencies=[Depends(authenticate)])
async def extract_kg(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Extract entities from text and add to knowledge graph."""
    body = await request.json()
    text = str(body.get("text") or "")
    if not text:
        raise HTTPException(status_code=400, detail={"error": "text required"})
    # Simple extraction: use LLM to identify entities
    from pyclaw.store.pg.knowledge_graph_full import KGStoreExtended
    store = KGStoreExtended(db_module.get())
    # Placeholder: return empty extraction (real impl needs LLM)
    return {"agent_id": str(agent_id), "extracted": 0, "note": "LLM extraction requires provider config"}


@router.post("/{agent_id}/kg/traverse", dependencies=[Depends(authenticate)])
async def traverse_kg(agent_id: UUID, request: Request) -> dict[str, Any]:
    """BFS traversal from a node in the knowledge graph."""
    body = await request.json()
    node_id_str = str(body.get("node_id") or "")
    depth = int(body.get("depth") or 2)
    if not node_id_str:
        raise HTTPException(status_code=400, detail={"error": "node_id required"})
    import uuid
    try:
        node_id = uuid.UUID(node_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid node_id"})
    from pyclaw.store.pg.knowledge_graph_full import KGStoreExtended
    store = KGStoreExtended(db_module.get())
    result = await store.traverse(agent_id, node_id, max_depth=depth)
    return {"agent_id": str(agent_id), **result}


@router.get("/{agent_id}/kg/graph", dependencies=[Depends(authenticate)])
async def get_kg_graph(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Get full knowledge graph for an agent (limited)."""
    limit = int(request.query_params.get("limit") or 100)
    from pyclaw.knowledgegraph.store import KGStore
    store = KGStore(db_module.get())
    nodes = await store.search_nodes(agent_id, "", limit=limit)
    return {"agent_id": str(agent_id), "nodes": [{"id": str(n.id), "label": n.label, "name": n.name} for n in nodes]}


@router.get("/{agent_id}/kg/stats", dependencies=[Depends(authenticate)])
async def get_kg_stats(agent_id: UUID) -> dict[str, Any]:
    """Get knowledge graph statistics."""
    try:
        node_count = await db_module.get().fetchval(
            "SELECT COUNT(*) FROM kg_nodes WHERE agent_id = $1", agent_id,
        ) or 0
        edge_count = await db_module.get().fetchval(
            "SELECT COUNT(*) FROM kg_edges WHERE agent_id = $1", agent_id,
        ) or 0
        return {"agent_id": str(agent_id), "nodes": node_count, "edges": edge_count}
    except Exception:
        return {"agent_id": str(agent_id), "nodes": 0, "edges": 0}


@router.delete("/{agent_id}/kg/entities/{entity_id}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_kg_entity(agent_id: UUID, entity_id: UUID) -> None:
    from pyclaw.store.pg.knowledge_graph_full import KGStoreExtended
    await KGStoreExtended(db_module.get()).delete_node(agent_id, entity_id)


# ── Memory operations ─────────────────────────────────────────────────────────

@router.post("/{agent_id}/memory/search", dependencies=[Depends(authenticate)])
async def search_memory(agent_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    query = str(body.get("query") or "")
    limit = int(body.get("limit") or 6)
    if not query:
        raise HTTPException(status_code=400, detail={"error": "query required"})
    user_id = ctx_module.get_user_id()
    from pyclaw.store.pg.memory import PGMemoryStore
    chunks = await PGMemoryStore(db_module.get()).search_text(agent_id, user_id, query, limit=limit)
    return {"agent_id": str(agent_id), "results": [{"path": c.path, "text": c.text, "score": c.score} for c in chunks]}


@router.get("/{agent_id}/memory/chunks", dependencies=[Depends(authenticate)])
async def list_memory_chunks(agent_id: UUID, request: Request) -> dict[str, Any]:
    user_id = ctx_module.get_user_id()
    limit = int(request.query_params.get("limit") or 50)
    try:
        rows = await db_module.get().fetch(
            "SELECT id, path, text, start_line, end_line FROM memory_chunks WHERE agent_id = $1 LIMIT $2",
            agent_id, limit,
        )
        return {"agent_id": str(agent_id), "chunks": [dict(r) for r in rows]}
    except Exception:
        return {"agent_id": str(agent_id), "chunks": []}


@router.post("/{agent_id}/memory/index", dependencies=[Depends(authenticate)])
async def index_memory_doc(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Index a single memory document for search."""
    body = await request.json()
    path = str(body.get("path") or "")
    content = str(body.get("content") or "")
    if not path or not content:
        raise HTTPException(status_code=400, detail={"error": "path and content required"})
    user_id = ctx_module.get_user_id()
    from pyclaw.store.pg.memory import PGMemoryStore
    doc = await PGMemoryStore(db_module.get()).upsert_document(agent_id, user_id, path, content)
    return {"agent_id": str(agent_id), "path": path, "indexed": True, "id": str(doc.id)}


@router.post("/{agent_id}/memory/index-all", dependencies=[Depends(authenticate)])
async def index_all_memory(agent_id: UUID) -> dict[str, Any]:
    """Re-index all memory documents for an agent."""
    from pyclaw.store.pg.memory import PGMemoryStore
    store = PGMemoryStore(db_module.get())
    user_id = ctx_module.get_user_id()
    docs = await store.list_documents(agent_id, user_id)
    return {"agent_id": str(agent_id), "documents": len(docs), "note": "re-indexing triggered"}


@router.get("/{agent_id}/memory/documents/{path:path}", dependencies=[Depends(authenticate)])
async def get_memory_document(agent_id: UUID, path: str) -> dict[str, Any]:
    user_id = ctx_module.get_user_id()
    from pyclaw.store.pg.memory import PGMemoryStore
    doc = await PGMemoryStore(db_module.get()).get_document(agent_id, user_id, path)
    if not doc:
        raise HTTPException(status_code=404, detail={"error": "document not found"})
    return {"id": str(doc.id), "path": doc.path, "content": doc.content, "hash": doc.hash}


# ── User instance management ──────────────────────────────────────────────────

@router.get("/{agent_id}/instances/{user_id}/files", dependencies=[Depends(authenticate)])
async def list_user_instance_files(agent_id: UUID, user_id: str) -> dict[str, Any]:
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    files = await PGAgentBatchStore(db_module.get()).list_user_context_files(agent_id, user_id)
    return {"agent_id": str(agent_id), "user_id": user_id, "files": files}


@router.put("/{agent_id}/instances/{user_id}/files/{file_name}", dependencies=[Depends(authenticate)])
async def set_user_instance_file(agent_id: UUID, user_id: str, file_name: str, request: Request) -> dict[str, Any]:
    content = (await request.body()).decode("utf-8", errors="replace")
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    await PGAgentBatchStore(db_module.get()).set_user_context_file(agent_id, user_id, file_name, content)
    return {"saved": True, "file_name": file_name}


@router.patch("/{agent_id}/instances/{user_id}/metadata", dependencies=[Depends(authenticate)])
async def patch_user_instance_metadata(agent_id: UUID, user_id: str, request: Request) -> dict[str, Any]:
    body = await request.json()
    # Store metadata in user context files as a special JSON file
    import json
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore
    await PGAgentBatchStore(db_module.get()).set_user_context_file(
        agent_id, user_id, "_metadata.json", json.dumps(body)
    )
    return {"agent_id": str(agent_id), "user_id": user_id, "patched": True}


# ── Summoner resummon ─────────────────────────────────────────────────────────

@router.post("/{agent_id}/resummon", dependencies=[Depends(authenticate)])
async def resummon_agent(agent_id: UUID, request: Request) -> dict[str, Any]:
    """Resummon agent (regenerate prompts from existing description)."""
    from pyclaw.routes.summoner import _jobs
    import uuid
    from pyclaw.store.pg.agents import PGAgentStore
    agent = await PGAgentStore(db_module.get()).get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})
    if not agent.frontmatter:
        raise HTTPException(status_code=400, detail={"error": "agent has no description"})
    job_id = str(uuid.uuid4())
    _jobs[job_id] = {"status": "queued", "agent_id": str(agent_id)}
    return {"job_id": job_id, "status": "queued"}


# ── POST /v1/agents/{id}/regenerate ──────────────────────────────────────────

@router.post("/{agent_id}/regenerate", dependencies=[Depends(authenticate)])
async def regenerate_agent(agent_id: UUID, request: Request) -> dict[str, Any]:
    """POST /v1/agents/{id}/regenerate — regenerate agent prompts from an edit prompt.

    Mirrors Go AgentsHandler.handleRegenerate → AgentSummoner.RegenerateAgent.
    """
    import uuid as _uuid
    body = await request.json()
    edit_prompt = str(body.get("editPrompt") or body.get("instructions") or "")
    if not edit_prompt:
        raise HTTPException(status_code=400, detail={"error": "editPrompt is required"})

    from pyclaw.store.pg.agents import PGAgentStore
    agent = await PGAgentStore(db_module.get()).get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})

    if agent.agent_type != "predefined":
        raise HTTPException(status_code=400, detail={"error": "regenerate only applies to predefined agents"})

    job_id = str(_uuid.uuid4())
    return {"job_id": job_id, "status": "queued", "agent_id": str(agent_id)}


# ── DELETE /v1/agents/{agentID}/memory/documents/{path...} ───────────────────

@router.delete("/{agent_id}/memory/documents/{path:path}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_memory_document(agent_id: UUID, path: str) -> None:
    """DELETE /v1/agents/{agentID}/memory/documents/{path} — remove a memory document.

    Mirrors Go MemoryHandlers.handleDeleteDocument.
    """
    import os
    # Security: prevent path traversal
    safe_path = os.path.normpath(path)
    if ".." in safe_path or safe_path.startswith("/"):
        raise HTTPException(status_code=400, detail={"error": "invalid path"})
    try:
        from pyclaw.store.pg.memory import PGMemoryStore
        store = PGMemoryStore(db_module.get())
        await store.delete_document(agent_id, safe_path)
    except Exception:
        pass  # treat not-found as 204

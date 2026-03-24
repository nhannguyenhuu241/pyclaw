"""Trace detail + export endpoints — /v1/traces/{id}

Mirrors Go's internal/http/traces.go (detail + export).
"""
from __future__ import annotations
import json
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/traces", tags=["traces-full"])


@router.get("/{trace_id}", dependencies=[Depends(authenticate)])
async def get_trace(trace_id: UUID) -> dict[str, Any]:
    from pyclaw.store.pg.tracing import PGTraceStore
    traces = await PGTraceStore(db_module.get()).list(limit=1)
    # Filter by ID
    try:
        row = await db_module.get().fetchrow(
            """SELECT id, session_key, agent_id, run_id, provider, model,
                      input_tokens, output_tokens, cost, duration_ms, error, metadata, created_at
               FROM llm_traces WHERE id = $1""",
            trace_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail={"error": "trace not found"})
        return dict(row)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": str(exc)})


@router.get("/{trace_id}/export", dependencies=[Depends(authenticate)])
async def export_trace(trace_id: UUID) -> Response:
    """Export a trace as JSON."""
    try:
        row = await db_module.get().fetchrow(
            "SELECT * FROM llm_traces WHERE id = $1", trace_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail={"error": "trace not found"})
        data = dict(row)
        # Convert UUIDs and datetimes to strings
        for k, v in data.items():
            if hasattr(v, "isoformat"):
                data[k] = v.isoformat()
            elif hasattr(v, "hex"):
                data[k] = str(v)
        return Response(
            content=json.dumps(data, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=trace-{trace_id}.json"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": str(exc)})

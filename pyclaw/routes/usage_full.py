"""Usage full endpoints — breakdown + costs summary.

Mirrors Go's internal/http/usage.go (breakdown + costs).
"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta
from typing import Any
from fastapi import APIRouter, Depends, Request
from pyclaw import db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1", tags=["usage-full"])


@router.get("/usage/breakdown", dependencies=[Depends(authenticate)])
async def get_usage_breakdown(request: Request) -> dict[str, Any]:
    params = request.query_params
    group_by = str(params.get("groupBy") or "provider")
    from_str = str(params.get("from") or "")
    to_str = str(params.get("to") or "")
    from_dt = None
    to_dt = None
    try:
        if from_str:
            from_dt = datetime.fromisoformat(from_str)
        if to_str:
            to_dt = datetime.fromisoformat(to_str)
    except Exception:
        pass
    from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
    rows = await PGUsageSnapshotStore(db_module.get()).get_breakdown(
        from_dt=from_dt, to_dt=to_dt, group_by=group_by,
    )
    return {"breakdown": rows, "group_by": group_by}


@router.get("/costs/summary", dependencies=[Depends(authenticate)])
async def get_costs_summary(request: Request) -> dict[str, Any]:
    params = request.query_params
    days = int(params.get("days") or 30)
    now = datetime.now(timezone.utc)
    from_dt = now - timedelta(days=days)
    from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
    store = PGUsageSnapshotStore(db_module.get())
    breakdown = await store.get_breakdown(from_dt=from_dt, to_dt=now, group_by="provider")
    total_cost = sum(r.get("total_cost") or 0 for r in breakdown)
    total_tokens = sum((r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in breakdown)
    return {
        "period_days": days,
        "total_cost_usd": round(total_cost, 6),
        "total_tokens": total_tokens,
        "by_provider": breakdown,
    }

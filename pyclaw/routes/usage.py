"""Usage endpoints — /v1/usage"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.snapshots import PGUsageSnapshotStore

router = APIRouter(prefix="/v1/usage", tags=["usage"])


@router.get("/timeseries", dependencies=[Depends(authenticate)])
async def get_timeseries(request: Request) -> dict[str, Any]:
    params = request.query_params
    group_by = str(params.get("groupBy") or "hour")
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
    store = PGUsageSnapshotStore(db_module.get())
    rows = await store.get_time_series(from_dt=from_dt, to_dt=to_dt, group_by=group_by)
    return {"timeseries": rows}


@router.get("/summary", dependencies=[Depends(authenticate)])
async def get_summary() -> dict[str, Any]:
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    store = PGUsageSnapshotStore(db_module.get())
    rows = await store.get_time_series(from_dt=now - timedelta(days=30), to_dt=now)
    return {"summary": {"buckets": len(rows), "period": "30d"}}

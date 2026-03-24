"""usage.* WS RPC methods — timeseries + breakdown.

Mirrors Go's internal/gateway/methods/usage.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_UNAUTHORIZED, RequestFrame, error_response, ok_response,
)


def make_usage_methods(pool):
    from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
    from datetime import datetime, timezone

    def _store():
        return PGUsageSnapshotStore(pool)

    async def handle_timeseries(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            params = {}
        from_str = params.get("from") or ""
        to_str = params.get("to") or ""
        group_by = str(params.get("groupBy") or "hour")
        from_dt = None
        to_dt = None
        try:
            if from_str:
                from_dt = datetime.fromisoformat(str(from_str))
            if to_str:
                to_dt = datetime.fromisoformat(str(to_str))
        except Exception:
            pass
        rows = await _store().get_time_series(from_dt=from_dt, to_dt=to_dt, group_by=group_by)
        await client.send_response(ok_response(frame.id, {"timeseries": rows}))

    async def handle_summary(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        # Simple: return last 24h stats
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        rows = await _store().get_time_series(from_dt=now - timedelta(hours=24), to_dt=now)
        # Aggregate
        total_input = sum(r.get("sum", 0) for r in rows)
        await client.send_response(ok_response(frame.id, {
            "summary": {"rows": len(rows), "period": "24h"},
        }))

    return {
        "usage.timeseries": handle_timeseries,
        "usage.summary":    handle_summary,
    }

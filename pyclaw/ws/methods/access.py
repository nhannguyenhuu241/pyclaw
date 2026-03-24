"""access.* WS RPC methods + quota.*.

Mirrors Go's internal/gateway/methods/access.go + quota_methods.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_UNAUTHORIZED, RequestFrame, error_response, ok_response,
)


def make_access_methods(pool=None):
    from pyclaw.permissions.policy import PolicyEngine

    engine = PolicyEngine()

    async def handle_check(client: WSClient, frame: RequestFrame) -> None:
        """Check if client has access to a specific method/resource."""
        params = frame.params or {}
        method = str(params.get("method") or "") if isinstance(params, dict) else ""
        role = str(params.get("role") or "viewer") if isinstance(params, dict) else "viewer"
        user_id = client.user_id or ""

        allowed, reason = engine.can_access_method(user_id, role, method)
        await client.send_response(ok_response(frame.id, {
            "allowed": allowed,
            "method": method,
            "reason": reason or "ok",
        }))

    async def handle_quota_get(client: WSClient, frame: RequestFrame) -> None:
        """Get usage quota for current user/tenant."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        # Return basic quota info (configurable per deployment)
        await client.send_response(ok_response(frame.id, {
            "user_id": client.user_id,
            "quota": {
                "requests_per_minute": 60,
                "tokens_per_day": 1_000_000,
                "concurrent_sessions": 10,
            },
            "usage": {"requests_this_minute": 0, "tokens_today": 0},
        }))

    async def handle_quota_check(client: WSClient, frame: RequestFrame) -> None:
        """Check if client is within quota limits."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        # Simplified: always within quota (real implementation uses Redis counters)
        await client.send_response(ok_response(frame.id, {
            "within_quota": True,
            "remaining": {"requests": 60, "tokens": 1_000_000},
        }))

    return {
        "access.check": handle_check,
        "quota.get":    handle_quota_get,
        "quota.check":  handle_quota_check,
    }

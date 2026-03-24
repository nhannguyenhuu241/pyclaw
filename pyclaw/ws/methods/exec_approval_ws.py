"""exec.approve / exec.deny WS RPC methods.

Mirrors Go's internal/gateway/methods/exec_approval.go.
Resolves pending exec approval requests created by ExecApprovalTool.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_exec_approval_methods():
    from pyclaw.tools.exec_approval import resolve, list_pending

    async def handle_approve(client: WSClient, frame: RequestFrame) -> None:
        """Approve a pending exec request."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        request_id = str(params.get("requestId") or params.get("request_id") or "") if isinstance(params, dict) else ""
        note = str(params.get("note") or "") if isinstance(params, dict) else ""
        if not request_id:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "requestId required"))
            return
        found = resolve(request_id, approved=True, note=note)
        if not found:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "approval request not found or already resolved"))
            return
        await client.send_response(ok_response(frame.id, {"approved": True, "request_id": request_id}))

    async def handle_deny(client: WSClient, frame: RequestFrame) -> None:
        """Deny a pending exec request."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        request_id = str(params.get("requestId") or params.get("request_id") or "") if isinstance(params, dict) else ""
        reason = str(params.get("reason") or "") if isinstance(params, dict) else ""
        if not request_id:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "requestId required"))
            return
        found = resolve(request_id, approved=False, note=reason)
        if not found:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "approval request not found or already resolved"))
            return
        await client.send_response(ok_response(frame.id, {"denied": True, "request_id": request_id}))

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        """List all pending exec approval requests."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        pending = list_pending()
        await client.send_response(ok_response(frame.id, {"pending": pending, "count": len(pending)}))

    return {
        "exec.approve": handle_approve,
        "exec.deny":    handle_deny,
        "exec.pending": handle_list,
    }

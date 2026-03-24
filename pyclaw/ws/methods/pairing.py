"""pairing.* WS RPC methods.

Mirrors Go's internal/gateway/methods/pairing.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_pairing_methods(pool):
    from pyclaw.store.pg.pairing import PGPairingStore

    def _store():
        return PGPairingStore(pool)

    async def handle_request(client: WSClient, frame: RequestFrame) -> None:
        """Request pairing — returns a code for the sender to present."""
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        sender_id = str(params.get("senderId") or "")
        channel = str(params.get("channel") or "")
        chat_id = str(params.get("chatId") or "")
        account_id = str(params.get("accountId") or client.user_id)
        if not sender_id or not channel:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "senderId and channel required"))
            return
        try:
            code = await _store().request_pairing(
                sender_id=sender_id,
                channel=channel,
                chat_id=chat_id,
                account_id=account_id,
                metadata=params.get("metadata"),
            )
            await client.send_response(ok_response(frame.id, {"code": code}))
        except ValueError as exc:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, str(exc)))

    async def handle_approve(client: WSClient, frame: RequestFrame) -> None:
        """Approve pairing by code."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        code = str(params.get("code") or "") if isinstance(params, dict) else ""
        if not code:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "code required"))
            return
        device = await _store().approve_pairing(code, client.user_id)
        if not device:
            await client.send_response(error_response(frame.id, "not_found", "pairing code not found or expired"))
            return
        await client.send_response(ok_response(frame.id, device.model_dump(mode="json")))

    async def handle_deny(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        code = str(params.get("code") or "") if isinstance(params, dict) else ""
        if not code:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "code required"))
            return
        try:
            await _store().deny_pairing(code)
            await client.send_response(ok_response(frame.id, {"denied": True}))
        except ValueError as exc:
            await client.send_response(error_response(frame.id, "not_found", str(exc)))

    async def handle_list_pending(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        pending = await _store().list_pending()
        await client.send_response(ok_response(frame.id, {
            "pending": [p.model_dump(mode="json") for p in pending],
        }))

    async def handle_list_paired(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        paired = await _store().list_paired()
        await client.send_response(ok_response(frame.id, {
            "paired": [p.model_dump(mode="json") for p in paired],
        }))

    async def handle_revoke(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        sender_id = str(params.get("senderId") or "")
        channel = str(params.get("channel") or "")
        if not sender_id or not channel:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "senderId and channel required"))
            return
        await _store().revoke_pairing(sender_id, channel)
        await client.send_response(ok_response(frame.id, {"revoked": True}))

    return {
        "pairing.request":      handle_request,
        "pairing.approve":      handle_approve,
        "pairing.deny":         handle_deny,
        "pairing.list_pending": handle_list_pending,
        "pairing.list_paired":  handle_list_paired,
        "pairing.revoke":       handle_revoke,
    }

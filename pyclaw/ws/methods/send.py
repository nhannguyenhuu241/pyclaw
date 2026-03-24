"""send.* WS RPC methods — send message to channel.

Mirrors Go's internal/gateway/methods/send.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_send_methods():
    async def handle_message(client: WSClient, frame: RequestFrame) -> None:
        """Send a message to a channel via the channel manager."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        channel = str(params.get("channel") or "")
        chat_id = str(params.get("chatId") or "")
        text = str(params.get("text") or params.get("message") or "")
        if not channel or not chat_id or not text:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "channel, chatId, text required"))
            return

        from pyclaw.channels.manager import get_channel_manager
        from pyclaw.channels.protocol import OutboundMessage
        mgr = get_channel_manager()
        if mgr:
            msg = OutboundMessage(
                channel=channel,
                chat_id=chat_id,
                text=text,
                thread_id=str(params.get("threadId") or ""),
            )
            await mgr.send(msg)

        await client.send_response(ok_response(frame.id, {"sent": True}))

    return {
        "send.message": handle_message,
    }

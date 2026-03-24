"""channels.* WS RPC methods — channel list/status.

Mirrors Go's internal/gateway/methods/channels.go.
"""
from __future__ import annotations

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_UNAUTHORIZED, RequestFrame, error_response, ok_response,
)


def make_channels_list_methods():
    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        """List all configured channels and their status."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        from pyclaw.channels.manager import get_channel_manager
        mgr = get_channel_manager()
        if not mgr:
            await client.send_response(ok_response(frame.id, {"channels": []}))
            return
        status = mgr.status()
        channels = [
            {"name": name, "type": info.get("type", "unknown"), "running": info.get("running", False)}
            for name, info in status.items()
        ]
        await client.send_response(ok_response(frame.id, {"channels": channels}))

    async def handle_status(client: WSClient, frame: RequestFrame) -> None:
        """Get status of a specific channel."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "authentication required"))
            return
        params = frame.params or {}
        channel_name = str(params.get("name") or "") if isinstance(params, dict) else ""
        from pyclaw.channels.manager import get_channel_manager
        mgr = get_channel_manager()
        if mgr and channel_name:
            ch = mgr.get(channel_name)
            if ch:
                await client.send_response(ok_response(frame.id, {
                    "name": channel_name,
                    "type": ch.channel_type,
                    "running": ch.is_running(),
                }))
                return
        await client.send_response(error_response(frame.id, "not_found", f"channel '{channel_name}' not found"))

    return {
        "channels.list":   handle_list,
        "channels.status": handle_status,
    }

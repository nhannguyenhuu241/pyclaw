"""WS Method Router + connect handshake.

Mirrors Go's internal/gateway/router.go + methods/connect.go.
"""
from __future__ import annotations

import hmac
from typing import Any, Awaitable, Callable

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    PROTOCOL_VERSION,
    ERR_UNAUTHORIZED, ERR_INVALID_REQUEST, ERR_NOT_FOUND,
    RequestFrame, ResponseFrame,
    error_response, ok_response,
)

# Handler signature: async fn(client, frame) → None
# Handler is responsible for sending response via client.send_response()
HandlerFn = Callable[[WSClient, RequestFrame], Awaitable[None]]


class MethodRouter:
    def __init__(self) -> None:
        self._handlers: dict[str, HandlerFn] = {}

    def register(self, method: str, handler: HandlerFn) -> None:
        self._handlers[method] = handler

    async def dispatch(self, client: WSClient, frame: RequestFrame) -> None:
        handler = self._handlers.get(frame.method)
        if handler is None:
            await client.send_response(
                error_response(frame.id, ERR_NOT_FOUND, f"unknown method: {frame.method}")
            )
            return
        # Require auth for all methods except "connect"
        if frame.method != "connect" and not client.authenticated:
            await client.send_response(
                error_response(frame.id, ERR_UNAUTHORIZED, "not authenticated — send connect first")
            )
            return
        try:
            await handler(client, frame)
        except Exception as exc:
            from pyclaw.logging_config import get_logger
            get_logger("pyclaw.ws.router").error("handler_error",
                                                   method=frame.method, error=str(exc))
            await client.send_response(
                error_response(frame.id, "internal_error", str(exc))
            )


def make_connect_handler(gateway_token: str) -> HandlerFn:
    """Build a connect handler that validates token + protocol version."""

    async def handle_connect(client: WSClient, frame: RequestFrame) -> None:
        params = frame.params or {}
        if isinstance(params, dict):
            token = params.get("token", "")
            user_id = params.get("userId", "") or params.get("user_id", "")
            locale = params.get("locale", "en")
            client_version = int(params.get("version", 0))
        else:
            await client.send_response(
                error_response(frame.id, ERR_INVALID_REQUEST, "params must be object")
            )
            return

        # Protocol version check (0 means client didn't send version — skip check)
        if client_version and client_version != PROTOCOL_VERSION:
            await client.send_response(
                error_response(
                    frame.id, ERR_INVALID_REQUEST,
                    f"protocol version mismatch: server={PROTOCOL_VERSION} client={client_version}"
                )
            )
            return

        # Token validation (constant-time).
        # When gateway_token is configured (non-empty), every client must present it.
        # Empty gateway_token = open/dev mode, no auth required (same as HTTP behavior).
        if gateway_token:
            if not token or not hmac.compare_digest(token.encode(), gateway_token.encode()):
                await client.send_response(
                    error_response(frame.id, ERR_UNAUTHORIZED, "invalid token")
                )
                return

        client.authenticated = True
        client.user_id = user_id or ""
        client.locale = locale or "en"

        await client.send_response(ok_response(frame.id, {
            "clientId": client.id,
            "version": PROTOCOL_VERSION,
            "userId": client.user_id,
        }))

    return handle_connect

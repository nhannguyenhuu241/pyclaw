"""Channel webhook endpoints — /webhooks/{channel}

Receive platform webhook payloads and route to channel manager.
Mirrors Go's channel webhook handlers.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


async def _route_to_channel(channel_name: str, data: dict) -> None:
    """Route parsed inbound message to channel manager."""
    from pyclaw.channels.manager import get_channel_manager
    mgr = get_channel_manager()
    if not mgr:
        return
    ch = mgr.get(channel_name)
    if not ch:
        return
    # Channel-specific parsing
    channel_type = getattr(ch, "channel_type", "")
    msg = None
    if channel_type == "telegram":
        msg = ch.parse_event(data) if hasattr(ch, "parse_event") else None
    elif channel_type == "slack":
        msg = ch.parse_event(data) if hasattr(ch, "parse_event") else None
    elif channel_type == "discord":
        msg = ch.handle_interaction(data) if hasattr(ch, "handle_interaction") else None
    elif channel_type == "feishu":
        msg = ch.parse_event(data) if hasattr(ch, "parse_event") else None
    elif channel_type == "whatsapp":
        msgs = ch.parse_webhook(data) if hasattr(ch, "parse_webhook") else []
        for m in msgs:
            if m and hasattr(ch, "_handle_inbound"):
                await ch._handle_inbound(m)
        return
    elif channel_type == "zalo":
        msg = ch.parse_webhook(data) if hasattr(ch, "parse_webhook") else None

    if msg and hasattr(ch, "_handle_inbound"):
        await ch._handle_inbound(msg)


@router.post("/telegram/{channel_name}")
async def telegram_webhook(channel_name: str, request: Request) -> dict[str, Any]:
    """Telegram Bot API webhook endpoint."""
    data = await request.json()
    await _route_to_channel(channel_name, data)
    return {"ok": True}


@router.post("/slack/{channel_name}")
async def slack_webhook(channel_name: str, request: Request) -> Any:
    """Slack Events API webhook endpoint."""
    data = await request.json()
    # Handle Slack URL verification challenge
    if data.get("type") == "url_verification":
        return {"challenge": data.get("challenge")}
    await _route_to_channel(channel_name, data)
    return {"ok": True}


@router.post("/discord/{channel_name}")
async def discord_webhook(channel_name: str, request: Request) -> dict[str, Any]:
    """Discord interaction webhook endpoint."""
    data = await request.json()
    # Discord sends PING for webhook verification
    if data.get("type") == 1:
        return {"type": 1}  # PONG
    await _route_to_channel(channel_name, data)
    return {"type": 4, "data": {"content": "OK"}}


@router.post("/feishu/{channel_name}")
async def feishu_webhook(channel_name: str, request: Request) -> Any:
    """Feishu/Lark webhook — URL verification + HMAC signature check."""
    from pyclaw.channels.feishu_parse import handle_challenge, verify_event_signature
    import json as _json
    body_bytes = await request.body()
    body_str = body_bytes.decode()
    try:
        data = _json.loads(body_str)
    except Exception:
        raise HTTPException(status_code=400, detail={"error": "invalid JSON"})

    # Handle URL verification challenge (no signature required for challenge)
    challenge = handle_challenge(data)
    if challenge:
        return {"challenge": challenge}

    # Verify HMAC signature for real events (C-4 fix)
    timestamp = request.headers.get("X-Lark-Request-Timestamp", "")
    nonce = request.headers.get("X-Lark-Request-Nonce", "")
    signature = request.headers.get("X-Lark-Signature", "")
    if timestamp and signature:
        from pyclaw.channels.manager import get_channel_manager
        mgr = get_channel_manager()
        ch = mgr.get(channel_name) if mgr else None
        app_secret = getattr(ch, "_app_secret", "") if ch else ""
        if app_secret and not verify_event_signature(app_secret, timestamp, nonce, body_str, signature):
            raise HTTPException(status_code=403, detail={"error": "invalid signature"})

    await _route_to_channel(channel_name, data)
    return {"code": 0}


@router.post("/whatsapp/{channel_name}")
async def whatsapp_webhook(channel_name: str, request: Request) -> dict[str, Any]:
    """WhatsApp Cloud API webhook endpoint."""
    data = await request.json()
    await _route_to_channel(channel_name, data)
    return {"ok": True}


@router.get("/whatsapp/{channel_name}")
async def whatsapp_webhook_verify(channel_name: str, request: Request) -> Any:
    """WhatsApp webhook subscription verification (GET)."""
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")
    if mode == "subscribe":
        # Return challenge to verify
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse(challenge or "")
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/zalo/{channel_name}")
async def zalo_webhook(channel_name: str, request: Request) -> dict[str, Any]:
    """Zalo OA webhook endpoint."""
    data = await request.json()
    await _route_to_channel(channel_name, data)
    return {"error": 0}

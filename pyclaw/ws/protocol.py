"""WebSocket Protocol v3 frame models.

Mirrors Go's pkg/protocol/frames.go exactly.
Frame types: "req" (client→server), "res" (server→client), "event" (server push).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

PROTOCOL_VERSION = 3

# Frame type constants
FRAME_REQ = "req"
FRAME_RES = "res"
FRAME_EVENT = "event"

# Error codes (mirrors Go protocol/errors.go)
ERR_UNAUTHORIZED = "unauthorized"
ERR_FORBIDDEN = "forbidden"
ERR_NOT_FOUND = "not_found"
ERR_INVALID_REQUEST = "invalid_request"
ERR_INTERNAL = "internal_error"
ERR_RATE_LIMITED = "rate_limited"


@dataclass
class ErrorShape:
    code: str
    message: str
    details: Any = None
    retryable: bool = False
    retry_after_ms: int = 0

    def to_dict(self) -> dict:
        d: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            d["details"] = self.details
        if self.retryable:
            d["retryable"] = True
        if self.retry_after_ms:
            d["retryAfterMs"] = self.retry_after_ms
        return d


@dataclass
class RequestFrame:
    type: str        # "req"
    id: str          # client-generated request ID
    method: str      # RPC method name
    params: Any = None

    @classmethod
    def from_dict(cls, data: dict) -> "RequestFrame":
        return cls(
            type=data.get("type", FRAME_REQ),
            id=data.get("id", ""),
            method=data.get("method", ""),
            params=data.get("params"),
        )


@dataclass
class ResponseFrame:
    type: str = FRAME_RES
    id: str = ""
    ok: bool = True
    payload: Any = None
    error: Optional[ErrorShape] = None

    def to_json(self) -> str:
        d: dict[str, Any] = {"type": self.type, "id": self.id, "ok": self.ok}
        if self.ok and self.payload is not None:
            d["payload"] = self.payload
        if not self.ok and self.error:
            d["error"] = self.error.to_dict()
        return json.dumps(d)


@dataclass
class EventFrame:
    type: str = FRAME_EVENT
    event: str = ""
    payload: Any = None
    seq: int = 0

    def to_json(self) -> str:
        d: dict[str, Any] = {"type": self.type, "event": self.event}
        if self.payload is not None:
            d["payload"] = self.payload
        if self.seq:
            d["seq"] = self.seq
        return json.dumps(d)


# ── Helpers ────────────────────────────────────────────────────────────────────

def ok_response(req_id: str, payload: Any = None) -> ResponseFrame:
    return ResponseFrame(id=req_id, ok=True, payload=payload)


def error_response(req_id: str, code: str, message: str) -> ResponseFrame:
    return ResponseFrame(id=req_id, ok=False, error=ErrorShape(code=code, message=message))


def make_event(event_name: str, payload: Any = None, seq: int = 0) -> EventFrame:
    return EventFrame(event=event_name, payload=payload, seq=seq)


_MAX_FRAME_BYTES = 1_000_000  # 1MB max message size


def parse_frame(raw: str | bytes) -> Optional[RequestFrame]:
    """Parse incoming WS message. Returns RequestFrame or None on error."""
    # Guard against oversized messages
    size = len(raw) if isinstance(raw, (str, bytes)) else 0
    if size > _MAX_FRAME_BYTES:
        return None
    try:
        data = json.loads(raw)
        if data.get("type") == FRAME_REQ:
            return RequestFrame.from_dict(data)
    except Exception:
        pass
    return None

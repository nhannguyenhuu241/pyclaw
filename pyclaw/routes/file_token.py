"""File token endpoint — POST /v1/file-token

Mirrors Go's internal/http/file_token.go.
Generate HMAC-signed short-lived tokens for authenticated file access.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/file-token", tags=["file-token"])


def _generate_token(path: str, expiry: int, secret: str) -> str:
    """Generate HMAC-SHA256 signed token: {path}:{expiry}:{sig}"""
    payload = f"{path}:{expiry}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_file_token(token: str, path: str, secret: str) -> bool:
    """Verify token and check expiry. Constant-time comparison.

    Uses rsplit(":", 2) so paths containing colons (e.g. wake session keys)
    are handled correctly. Format: {path}:{expiry}:{hmac_sig}
    """
    try:
        # rsplit from right: last 2 colons separate expiry and sig from path
        parts = token.rsplit(":", 2)
        if len(parts) != 3:
            return False
        tok_path, tok_expiry, tok_sig = parts
        if tok_path != path:
            return False
        if int(tok_expiry) < int(time.time()):
            return False
        expected = _generate_token(tok_path, int(tok_expiry), secret)
        return hmac.compare_digest(token.encode(), expected.encode())
    except Exception:
        return False


@router.post("", dependencies=[Depends(authenticate)])
async def create_file_token(request: Request) -> dict[str, Any]:
    """Generate a short-lived signed token for file access."""
    body = await request.json()
    path = str(body.get("path") or "")
    expires_in = int(body.get("expires_in") or 3600)
    if not path:
        raise HTTPException(status_code=400, detail={"error": "path is required"})
    if expires_in > 86400:
        expires_in = 86400  # max 24h

    cfg = get_config()
    secret = cfg.encryption_key or cfg.gateway.token or "default-secret"
    expiry = int(time.time()) + expires_in
    token = _generate_token(path, expiry, secret)

    return {
        "token": token,
        "path": path,
        "expires_at": expiry,
        "expires_in": expires_in,
    }

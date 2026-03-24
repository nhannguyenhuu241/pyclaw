"""Auth middleware — Bearer token + API key.

Mirrors Go's internal/http/auth.go:
- Bearer token: constant-time compare against GOCLAW_GATEWAY_TOKEN
- API key: SHA-256 hex hash → lookup api_keys table
- User ID from X-GoClaw-User-Id header (max 255 chars)
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
from typing import Optional

from fastapi import HTTPException, Request, status

from pyclaw import context
from pyclaw.config import get as get_config
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.auth")

MAX_USER_ID_LENGTH = 255


def _hash_api_key(raw_key: str) -> str:
    """SHA-256 hex digest of the raw API key."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        return None
    return authorization[len("Bearer "):]


def _token_match(provided: str, expected: str) -> bool:
    """Constant-time token comparison (prevents timing attacks)."""
    if not expected:
        return True
    return hmac.compare_digest(provided.encode(), expected.encode())


def _validate_user_id(uid: str) -> Optional[str]:
    """Return uid if valid, None if empty, raise if too long."""
    if not uid:
        return None
    if len(uid) > MAX_USER_ID_LENGTH:
        return None  # silently reject oversized IDs (Go logs a warning but accepts "")
    return uid


async def authenticate(request: Request) -> None:
    """Authenticate the request and populate context vars.

    Called as a FastAPI dependency. Sets context.user_id and context.tenant_id.
    Raises HTTPException 401 on auth failure.
    """
    from pyclaw.store.pg.api_keys import PGAPIKeyStore
    from pyclaw import db as db_module

    cfg = get_config()
    raw_token = _extract_bearer(request.headers.get("Authorization"))

    # ---- Locale from Accept-Language ----
    lang = request.headers.get("Accept-Language", "en")
    context.set_locale(lang[:2] if lang else "en")

    # ---- User ID from header ----
    raw_user_id = request.headers.get("X-GoClaw-User-Id", "")
    user_id = _validate_user_id(raw_user_id) or ""
    context.set_user_id(user_id)

    gateway_token = cfg.gateway.token

    # ---- Case 1: Gateway bearer token auth ----
    if raw_token and gateway_token and _token_match(raw_token, gateway_token):
        return  # authenticated as gateway admin

    # ---- Case 2: No token configured — open access ----
    if not gateway_token:
        return

    # ---- Case 3: API key auth (token doesn't match gateway token) ----
    if raw_token:
        try:
            pool = db_module.get()
            store = PGAPIKeyStore(pool)
            key_hash = _hash_api_key(raw_token)
            api_key = await store.get_by_hash(key_hash)
            if api_key:
                # If key has an owner_id, force user_id to that value
                if api_key.owner_id:
                    context.set_user_id(api_key.owner_id)
                # Update last_used async (fire-and-forget, errors suppressed)
                if api_key.id:
                    async def _update_last_used() -> None:
                        try:
                            await store.update_last_used(api_key.id)
                        except Exception as exc:
                            logger.warning("api_key_last_used_update_failed", error=str(exc))
                    asyncio.create_task(_update_last_used())
                return
        except Exception as exc:
            logger.warning("api_key_lookup_failed", error=str(exc))
            # Fall through to 401

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"error": "unauthorized"},
        headers={"WWW-Authenticate": "Bearer"},
    )

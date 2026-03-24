"""OAuth HTTP routes — /v1/oauth/{provider}

Mirrors Go's internal/http/oauth.go.
Provides OAuth2 authorization code flow for connecting external services.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from pyclaw import context as ctx_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/oauth", tags=["oauth"])


def _get_manager():
    from pyclaw.oauth.manager import OAuthManager
    # Return global manager (init'd in main.py lifespan or on-demand)
    try:
        from pyclaw.oauth import _manager
        if _manager:
            return _manager
    except ImportError:
        pass
    return OAuthManager()


@router.get("/{provider}/authorize", dependencies=[Depends(authenticate)])
async def oauth_authorize(provider: str) -> RedirectResponse:
    """Redirect user to OAuth2 provider authorization page."""
    user_id = ctx_module.get_user_id() or ""
    mgr = _get_manager()
    try:
        auth_url = mgr.get_auth_url(provider, user_id)
        return RedirectResponse(url=auth_url)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail={"error": str(exc)})


@router.get("/{provider}/callback", dependencies=[Depends(authenticate)])
async def oauth_callback(provider: str, request: Request) -> dict[str, Any]:
    """Handle OAuth2 callback — exchange code for token."""
    params = request.query_params
    code = str(params.get("code") or "")
    state = str(params.get("state") or "")
    error = str(params.get("error") or "")

    if error:
        raise HTTPException(status_code=400, detail={"error": f"OAuth error: {error}"})
    if not code or not state:
        raise HTTPException(status_code=400, detail={"error": "code and state required"})

    mgr = _get_manager()
    token = await mgr.handle_callback(provider, code, state)
    if not token:
        raise HTTPException(status_code=400, detail={"error": "invalid or expired state, or token exchange failed"})

    return {
        "provider": provider,
        "user_id": token.user_id,
        "scope": token.scope,
        "token_type": token.token_type,
        "expires_at": token.expires_at,
        "connected": True,
    }


@router.delete("/{provider}", status_code=204, dependencies=[Depends(authenticate)])
async def oauth_revoke(provider: str) -> None:
    """Revoke OAuth token for a provider."""
    user_id = ctx_module.get_user_id() or ""
    mgr = _get_manager()
    token = mgr.get_token(provider, user_id)
    if not token:
        raise HTTPException(status_code=404, detail={"error": "no token found for provider"})
    # Remove from in-memory store
    key = f"{provider}:{user_id}"
    mgr._tokens.pop(key, None)


@router.get("/status", dependencies=[Depends(authenticate)])
async def oauth_status() -> dict[str, Any]:
    """List connected OAuth providers for current user."""
    user_id = ctx_module.get_user_id() or ""
    mgr = _get_manager()
    connected = []
    for key, token in mgr._tokens.items():
        if token.user_id == user_id:
            connected.append({
                "provider": token.provider,
                "scope": token.scope,
                "expires_at": token.expires_at,
                "expired": token.is_expired(),
            })
    return {"providers": connected}

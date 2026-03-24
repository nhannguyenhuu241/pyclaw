"""Miscellaneous HTTP endpoints.

Covers: shell-deny-groups, memory documents, provider auth status,
pending-messages compact, packages/runtimes, tenant-users.
"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, Request
from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate

router = APIRouter(tags=["misc"])


# ── Shell deny groups ─────────────────────────────────────────────────────────

@router.get("/v1/shell-deny-groups", dependencies=[Depends(authenticate)])
async def get_shell_deny_groups() -> dict[str, Any]:
    """Get configured shell deny pattern groups."""
    from pyclaw.tools.shell_policy import MEDIUM_POLICY, AGGRESSIVE_POLICY
    return {
        "groups": {
            "medium": MEDIUM_POLICY.medium_deny,
            "aggressive": AGGRESSIVE_POLICY.aggressive_deny,
            "core": MEDIUM_POLICY.core_deny,
        }
    }


# ── Memory documents global view ──────────────────────────────────────────────

@router.get("/v1/memory/documents", dependencies=[Depends(authenticate)])
async def list_all_memory_documents(request: Request) -> dict[str, Any]:
    """List memory documents across all agents for current user."""
    user_id = ctx_module.get_user_id()
    limit = int(request.query_params.get("limit") or 50)
    try:
        rows = await db_module.get().fetch(
            "SELECT id, agent_id, path, hash, created_at FROM memory_documents WHERE user_id = $1 LIMIT $2",
            user_id, limit,
        )
        return {"documents": [dict(r) for r in rows]}
    except Exception:
        return {"documents": []}


# ── Provider auth status ──────────────────────────────────────────────────────

@router.get("/v1/providers/claude-cli/auth-status", dependencies=[Depends(authenticate)])
async def get_claude_cli_auth_status() -> dict[str, Any]:
    """Check if Claude CLI is authenticated."""
    from pyclaw.providers.claude_cli import ClaudeCLIProvider
    provider = ClaudeCLIProvider()
    authenticated = await provider.is_authenticated()
    return {"authenticated": authenticated, "provider": "claude_cli"}


@router.get("/v1/auth/openai/status", dependencies=[Depends(authenticate)])
async def get_openai_auth_status() -> dict[str, Any]:
    """Check OpenAI OAuth connection status."""
    user_id = ctx_module.get_user_id() or ""
    from pyclaw.oauth.manager import OAuthManager
    mgr = OAuthManager()
    token = mgr.get_token("openai", user_id)
    return {"connected": token is not None, "expired": token.is_expired() if token else None}


@router.post("/v1/auth/openai/start", dependencies=[Depends(authenticate)])
async def start_openai_auth() -> dict[str, Any]:
    """Start OpenAI OAuth flow."""
    user_id = ctx_module.get_user_id() or ""
    from pyclaw.oauth.manager import OAuthManager, OAuthProvider
    mgr = OAuthManager()
    # Register OpenAI provider if not already
    provider = OAuthProvider(
        name="openai",
        client_id="",  # configured via env
        client_secret="",
        auth_url="https://platform.openai.com/oauth/authorize",
        token_url="https://api.openai.com/v1/oauth/token",
        scopes=["openai.model.request"],
        redirect_uri="",
    )
    mgr.register_provider(provider)
    try:
        auth_url = mgr.get_auth_url("openai", user_id)
        return {"auth_url": auth_url}
    except Exception as exc:
        return {"auth_url": "", "error": str(exc)}


@router.post("/v1/auth/openai/callback", dependencies=[Depends(authenticate)])
async def openai_auth_callback(request: Request) -> dict[str, Any]:
    body = await request.json()
    code = str(body.get("code") or "")
    state = str(body.get("state") or "")
    from pyclaw.oauth.manager import OAuthManager
    mgr = OAuthManager()
    token = await mgr.handle_callback("openai", code, state)
    if not token:
        return {"ok": False, "error": "callback failed"}
    return {"ok": True, "scope": token.scope}


@router.post("/v1/auth/openai/logout", dependencies=[Depends(authenticate)])
async def openai_auth_logout() -> dict[str, Any]:
    user_id = ctx_module.get_user_id() or ""
    from pyclaw.oauth.manager import OAuthManager
    mgr = OAuthManager()
    key = f"openai:{user_id}"
    mgr._tokens.pop(key, None)
    return {"logged_out": True}


# ── Pending messages compact ──────────────────────────────────────────────────

@router.post("/v1/pending-messages/compact", dependencies=[Depends(authenticate)])
async def compact_pending_messages(request: Request) -> dict[str, Any]:
    """Compact pending messages (summarize + delete old)."""
    params = request.query_params
    channel_name = str(params.get("channel") or "")
    history_key = str(params.get("key") or "")
    if not channel_name or not history_key:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail={"error": "channel and key required"})
    from pyclaw.store.pg.pending_messages import PGPendingMessageStore
    msgs = await PGPendingMessageStore(db_module.get()).list_by_key(channel_name, history_key)
    if len(msgs) <= 1:
        return {"compacted": False, "reason": "not enough messages"}
    # Simple compact: delete all and keep summary
    delete_ids = [m.id for m in msgs]
    from pyclaw.store.models import PendingMessageData
    summary = PendingMessageData(
        channel_name=channel_name, history_key=history_key,
        sender="system", sender_id="system",
        body=f"[Compacted {len(msgs)} messages]",
        is_summary=True,
    )
    await PGPendingMessageStore(db_module.get()).compact(delete_ids, summary)
    return {"compacted": True, "messages_compacted": len(msgs)}


# ── Packages runtimes ─────────────────────────────────────────────────────────

@router.get("/v1/packages/runtimes", dependencies=[Depends(authenticate)])
async def list_package_runtimes() -> dict[str, Any]:
    import sys
    return {"runtimes": [{"name": "python", "version": sys.version.split()[0], "executable": sys.executable}]}


# ── Tenant users ──────────────────────────────────────────────────────────────

@router.get("/v1/tenant-users", dependencies=[Depends(authenticate)])
async def list_tenant_users(request: Request) -> dict[str, Any]:
    """List all users in the current tenant."""
    try:
        rows = await db_module.get().fetch(
            "SELECT id, tenant_id, user_id, display_name, role, created_at FROM tenant_users ORDER BY created_at LIMIT 100"
        )
        return {"users": [dict(r) for r in rows]}
    except Exception:
        return {"users": []}

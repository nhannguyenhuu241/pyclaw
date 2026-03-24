"""Provider models + verify endpoints — /v1/providers/{id}/models, /verify

Mirrors Go's internal/http/provider_models.go + provider_verify.go.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/providers", tags=["provider-models"])


@router.get("/{provider_id}/models", dependencies=[Depends(authenticate)])
async def list_provider_models(provider_id: UUID) -> dict[str, Any]:
    """List available models for a provider."""
    from pyclaw.store.pg.providers import PGLLMProviderStore
    from pyclaw.providers.factory import ProviderFactory
    cfg = get_config()
    pool = db_module.get()
    store = PGLLMProviderStore(pool, cfg.encryption_key)
    provider_data = await store.get(provider_id)
    if not provider_data:
        raise HTTPException(status_code=404, detail={"error": "provider not found"})

    factory = ProviderFactory(pool, cfg.encryption_key)
    provider = await factory.get(provider_data.name)
    if not provider:
        return {"models": [], "provider": str(provider_id)}

    # Try to list models from provider API
    models = []
    try:
        import httpx
        api_base = getattr(provider, "_base_url", "https://api.openai.com/v1")
        api_key = getattr(provider, "_api_key", "")
        if api_key and "openai" in api_base:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{api_base}/models",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                if resp.status_code == 200:
                    for m in resp.json().get("data", []):
                        models.append({"id": m.get("id"), "owned_by": m.get("owned_by", "")})
    except Exception:
        pass

    return {"models": models, "provider_id": str(provider_id), "provider_name": provider_data.name}


@router.post("/{provider_id}/verify", dependencies=[Depends(authenticate)])
async def verify_provider(provider_id: UUID) -> dict[str, Any]:
    """Test provider connectivity with a minimal API call."""
    from pyclaw.store.pg.providers import PGLLMProviderStore
    from pyclaw.providers.factory import ProviderFactory
    from pyclaw.providers.types import ChatRequest, Message
    cfg = get_config()
    pool = db_module.get()
    store = PGLLMProviderStore(pool, cfg.encryption_key)
    provider_data = await store.get(provider_id)
    if not provider_data:
        raise HTTPException(status_code=404, detail={"error": "provider not found"})

    factory = ProviderFactory(pool, cfg.encryption_key)
    provider = await factory.get(provider_data.name)
    if not provider:
        return {"ok": False, "error": "provider not instantiated", "provider_id": str(provider_id)}

    try:
        resp = await provider.chat(ChatRequest(
            messages=[Message(role="user", content="Say 'ok' in one word.")],
            model=provider_data.name,
            options={"max_tokens": 5},
        ))
        return {
            "ok": True,
            "provider_id": str(provider_id),
            "response_preview": (resp.content or "")[:50],
        }
    except Exception as exc:
        return {
            "ok": False,
            "provider_id": str(provider_id),
            "error": str(exc)[:200],
        }

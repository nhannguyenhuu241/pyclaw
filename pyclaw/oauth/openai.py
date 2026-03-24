"""OpenAI OAuth provider. Mirrors Go internal/oauth/openai.go."""
from __future__ import annotations
import logging
from typing import Optional
from pyclaw.oauth.token import OAuthToken, get_token_store

logger = logging.getLogger("pyclaw.oauth.openai")

DEFAULT_PROVIDER_NAME = "openai-codex"
REFRESH_TOKEN_SECRET_KEY = "oauth.openai-codex.refresh_token"


class OpenAITokenSource:
    """Provides valid OpenAI OAuth access tokens with automatic refresh."""

    def __init__(self, provider_name: str = DEFAULT_PROVIDER_NAME) -> None:
        self._provider_name = provider_name
        self._store = get_token_store()

    async def get_token(self) -> Optional[str]:
        """Get a valid access token, refreshing if needed."""
        token = self._store.get(self._provider_name)
        if token and token.is_valid():
            return token.access_token
        if token and token.refresh_token:
            refreshed = await self._refresh(token.refresh_token)
            if refreshed:
                self._store.set(self._provider_name, refreshed)
                return refreshed.access_token
        return None

    async def _refresh(self, refresh_token: str) -> Optional[OAuthToken]:
        """Attempt token refresh using refresh_token."""
        import httpx
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/oauth/token",
                    json={
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_token,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                import time
                return OAuthToken(
                    access_token=data.get("access_token", ""),
                    refresh_token=data.get("refresh_token", refresh_token),
                    token_type=data.get("token_type", "Bearer"),
                    expires_at=time.time() + data.get("expires_in", 3600),
                    provider="openai",
                )
        except Exception as exc:
            logger.warning("openai token refresh failed: %s", exc)
            return None


__all__ = ["OpenAITokenSource", "DEFAULT_PROVIDER_NAME"]

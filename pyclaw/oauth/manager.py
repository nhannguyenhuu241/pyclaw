"""OAuth2 manager — authorization code flow + token storage.

Mirrors Go's internal/oauth/manager.go.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlencode

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.oauth")


@dataclass
class OAuthProvider:
    name: str
    client_id: str
    client_secret: str
    auth_url: str
    token_url: str
    scopes: list[str] = field(default_factory=list)
    redirect_uri: str = ""


@dataclass
class OAuthToken:
    provider: str
    user_id: str
    access_token: str
    refresh_token: str = ""
    expires_at: float = 0.0
    scope: str = ""
    token_type: str = "Bearer"

    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        return time.time() > self.expires_at - 60  # 60s buffer


class OAuthManager:
    """Manages OAuth2 flows and token lifecycle."""

    _STATE_MAX_AGE = 600  # 10 minutes
    _STATE_MAX_COUNT = 1000  # prevent unbounded growth

    def __init__(self) -> None:
        self._providers: dict[str, OAuthProvider] = {}
        self._states: dict[str, tuple[str, float]] = {}  # state → (user_id, created_at)
        self._tokens: dict[str, OAuthToken] = {}  # f"{provider}:{user_id}" → token

    def register_provider(self, provider: OAuthProvider) -> None:
        self._providers[provider.name] = provider

    def get_auth_url(self, provider_name: str, user_id: str) -> str:
        """Generate OAuth2 authorization URL with CSRF state."""
        provider = self._providers.get(provider_name)
        if not provider:
            raise ValueError(f"OAuth provider '{provider_name}' not configured")

        state = secrets.token_urlsafe(32)
        # Evict expired + cap size to prevent DoS via state exhaustion
        now = time.time()
        self._states = {
            k: v for k, v in self._states.items()
            if now - v[1] < self._STATE_MAX_AGE
        }
        if len(self._states) >= self._STATE_MAX_COUNT:
            # Evict oldest entry
            oldest = min(self._states, key=lambda k: self._states[k][1])
            del self._states[oldest]
        self._states[state] = (user_id, now)

        params = {
            "client_id": provider.client_id,
            "redirect_uri": provider.redirect_uri,
            "response_type": "code",
            "scope": " ".join(provider.scopes),
            "state": state,
        }
        return f"{provider.auth_url}?{urlencode(params)}"

    async def handle_callback(
        self, provider_name: str, code: str, state: str
    ) -> Optional[OAuthToken]:
        """Exchange authorization code for tokens."""
        entry = self._states.pop(state, None)
        if entry is None:
            user_id = None
        else:
            user_id, created_at = entry
            if time.time() - created_at > self._STATE_MAX_AGE:
                user_id = None  # state expired
        if not user_id:
            logger.warning("oauth.invalid_state", state=state)
            return None

        provider = self._providers.get(provider_name)
        if not provider:
            return None

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                provider.token_url,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": provider.redirect_uri,
                    "client_id": provider.client_id,
                    "client_secret": provider.client_secret,
                },
                headers={"Accept": "application/json"},
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()

        token = OAuthToken(
            provider=provider_name,
            user_id=user_id,
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_at=time.time() + data.get("expires_in", 3600),
            scope=data.get("scope", ""),
            token_type=data.get("token_type", "Bearer"),
        )
        self._tokens[f"{provider_name}:{user_id}"] = token
        logger.info("oauth.token_obtained", provider=provider_name, user=user_id)
        return token

    def get_token(self, provider_name: str, user_id: str) -> Optional[OAuthToken]:
        return self._tokens.get(f"{provider_name}:{user_id}")

    async def refresh_token(self, provider_name: str, user_id: str) -> Optional[OAuthToken]:
        token = self.get_token(provider_name, user_id)
        if not token or not token.refresh_token:
            return None

        provider = self._providers.get(provider_name)
        if not provider:
            return None

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                provider.token_url,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": token.refresh_token,
                    "client_id": provider.client_id,
                    "client_secret": provider.client_secret,
                },
                headers={"Accept": "application/json"},
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()

        token.access_token = data.get("access_token", token.access_token)
        if "refresh_token" in data:
            token.refresh_token = data["refresh_token"]
        token.expires_at = time.time() + data.get("expires_in", 3600)
        return token

"""OAuth token management. Mirrors Go internal/oauth/token.go."""
from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional

REFRESH_MARGIN_SECONDS = 300.0  # 5 minutes


@dataclass
class OAuthToken:
    access_token: str = ""
    refresh_token: str = ""
    token_type: str = "Bearer"
    expires_at: float = 0.0  # unix timestamp
    scopes: list[str] = field(default_factory=list)
    provider: str = ""

    def is_expired(self, margin: float = REFRESH_MARGIN_SECONDS) -> bool:
        if self.expires_at <= 0:
            return False
        return time.time() >= (self.expires_at - margin)

    def is_valid(self) -> bool:
        return bool(self.access_token) and not self.is_expired()

    def authorization_header(self) -> str:
        return f"{self.token_type} {self.access_token}"


class TokenStore:
    """In-memory token store (production uses DB via ConfigSecretsStore)."""

    def __init__(self) -> None:
        self._tokens: dict[str, OAuthToken] = {}

    def set(self, key: str, token: OAuthToken) -> None:
        self._tokens[key] = token

    def get(self, key: str) -> Optional[OAuthToken]:
        return self._tokens.get(key)

    def delete(self, key: str) -> None:
        self._tokens.pop(key, None)

    def list_keys(self) -> list[str]:
        return list(self._tokens.keys())


_default_store = TokenStore()


def get_token_store() -> TokenStore:
    return _default_store


__all__ = ["OAuthToken", "TokenStore", "get_token_store", "REFRESH_MARGIN_SECONDS"]

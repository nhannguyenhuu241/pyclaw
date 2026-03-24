"""Credential context — inject API credentials into tool executions."""
from __future__ import annotations
from typing import Optional

class CredentialContext:
    """Holds credentials for credential-aware tool execution."""
    
    def __init__(self) -> None:
        self._credentials: dict[str, str] = {}
    
    def set(self, key: str, value: str) -> None:
        self._credentials[key] = value
    
    def get(self, key: str) -> Optional[str]:
        return self._credentials.get(key)
    
    def as_env(self) -> dict[str, str]:
        return dict(self._credentials)
    
    def clear(self) -> None:
        self._credentials.clear()

_global_context = CredentialContext()

def get_credential_context() -> CredentialContext:
    return _global_context

__all__ = ["CredentialContext", "get_credential_context"]

"""Media provider chain — try multiple providers for media generation."""
from __future__ import annotations
from typing import Optional, Callable

class MediaProviderChain:
    """Chain of media providers, tries each in order until one succeeds."""
    
    def __init__(self) -> None:
        self._providers: list[tuple[str, Callable]] = []
    
    def add(self, name: str, provider_fn: Callable) -> "MediaProviderChain":
        self._providers.append((name, provider_fn))
        return self
    
    async def execute(self, *args, **kwargs) -> Optional[str]:
        for name, fn in self._providers:
            try:
                result = await fn(*args, **kwargs)
                if result:
                    return result
            except Exception:
                continue
        return None

__all__ = ["MediaProviderChain"]

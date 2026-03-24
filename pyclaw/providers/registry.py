"""Provider registry — multi-tenant provider management.

Mirrors Go internal/providers/registry.go.
Providers are keyed by "tenantID/name". Get falls back to master tenant.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional
from uuid import UUID

from pyclaw.providers.types import Provider

logger = logging.getLogger("pyclaw.providers.registry")

MASTER_TENANT_ID = UUID("0193a5b0-7000-7000-8000-000000000001")


def _compound_key(tenant_id: UUID, name: str) -> str:
    return f"{tenant_id}/{name}"


class ProviderRegistry:
    """Thread-safe multi-tenant provider registry.

    Providers are keyed by "tenantID/name". Get falls back to master tenant.
    """

    def __init__(self, tenant_from_ctx: Optional[Callable] = None) -> None:
        self._providers: dict[str, Provider] = {}
        self._lock = asyncio.Lock()
        self._tenant_from_ctx = tenant_from_ctx

    def _tenant_from_context(self, ctx: object) -> UUID:
        if self._tenant_from_ctx is not None:
            try:
                t = self._tenant_from_ctx(ctx)
                if t and t != UUID(int=0):
                    return t
            except Exception:
                pass
        return MASTER_TENANT_ID

    async def register(self, provider: Provider) -> None:
        """Register provider under master tenant."""
        await self.register_for_tenant(MASTER_TENANT_ID, provider)

    async def register_for_tenant(self, tenant_id: UUID, provider: Provider) -> None:
        """Register provider under a specific tenant."""
        async with self._lock:
            key = _compound_key(tenant_id, provider.name)
            if key in self._providers:
                old = self._providers[key]
                if hasattr(old, "close"):
                    try:
                        result = old.close()
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception:
                        pass
            self._providers[key] = provider

    async def unregister(self, name: str) -> None:
        """Remove provider from master tenant."""
        await self.unregister_for_tenant(MASTER_TENANT_ID, name)

    async def unregister_for_tenant(self, tenant_id: UUID, name: str) -> None:
        """Remove provider for a specific tenant."""
        async with self._lock:
            key = _compound_key(tenant_id, name)
            if key in self._providers:
                old = self._providers.pop(key)
                if hasattr(old, "close"):
                    try:
                        result = old.close()
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception:
                        pass

    def get(self, ctx: object, name: str) -> Optional[Provider]:
        """Return provider by name using tenant from context (fallback to master)."""
        return self.get_for_tenant(self._tenant_from_context(ctx), name)

    def get_for_tenant(self, tenant_id: UUID, name: str) -> Optional[Provider]:
        """Return provider by name for a specific tenant (fallback to master)."""
        # Try tenant-specific first
        if tenant_id != MASTER_TENANT_ID:
            p = self._providers.get(_compound_key(tenant_id, name))
            if p is not None:
                return p
        # Fallback to master
        return self._providers.get(_compound_key(MASTER_TENANT_ID, name))

    def get_or_raise(self, ctx: object, name: str) -> Provider:
        """Return provider by name or raise ValueError."""
        p = self.get(ctx, name)
        if p is None:
            raise ValueError(f"provider not found: {name}")
        return p

    def list(self, ctx: object) -> list[str]:
        """Return provider names visible to tenant in context."""
        return self.list_for_tenant(self._tenant_from_context(ctx))

    def list_for_tenant(self, tenant_id: UUID) -> list[str]:
        """Return provider names for a tenant (tenant-specific + master defaults)."""
        seen: set[str] = set()
        names: list[str] = []

        master_prefix = f"{MASTER_TENANT_ID}/"
        tenant_prefix = f"{tenant_id}/"

        # Tenant-specific first
        if tenant_id != MASTER_TENANT_ID:
            for key in self._providers:
                if key.startswith(tenant_prefix):
                    n = key[len(tenant_prefix):]
                    if n not in seen:
                        seen.add(n)
                        names.append(n)

        # Master tenant (not already overridden)
        for key in self._providers:
            if key.startswith(master_prefix):
                n = key[len(master_prefix):]
                if n not in seen:
                    seen.add(n)
                    names.append(n)

        return sorted(names)

    async def close(self) -> None:
        """Close all providers that implement close()."""
        async with self._lock:
            for key, p in list(self._providers.items()):
                if hasattr(p, "close"):
                    try:
                        result = p.close()
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as exc:
                        logger.warning("provider close error: key=%s err=%s", key, exc)
            self._providers.clear()

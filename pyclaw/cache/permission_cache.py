"""Permission cache — TTL cache for RBAC permission checks."""
from pyclaw.cache.cache import TTLCache


class PermissionCache:
    """Cache for permission check results to avoid repeated DB queries."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._cache: TTLCache = TTLCache(ttl=ttl, max_size=5000)

    def _key(self, user_id: str, resource: str, action: str) -> str:
        return f"{user_id}:{resource}:{action}"

    def get(self, user_id: str, resource: str, action: str) -> bool | None:
        return self._cache.get(self._key(user_id, resource, action))

    def set(self, user_id: str, resource: str, action: str, allowed: bool) -> None:
        self._cache.set(self._key(user_id, resource, action), allowed)

    def invalidate_user(self, user_id: str) -> None:
        """Invalidate all cached permissions for a user."""
        # TTLCache doesn't support prefix deletion, clear all on user change
        self._cache.clear()

    def clear(self) -> None:
        self._cache.clear()


_default_permission_cache = PermissionCache()


def get_permission_cache() -> PermissionCache:
    return _default_permission_cache


__all__ = ["PermissionCache", "get_permission_cache"]

"""Cache — in-memory TTL cache (optional Redis backend).

Mirrors Go's internal/cache/ pattern.
"""
from pyclaw.cache.memory import MemoryCache, get_cache, init_cache

__all__ = ["MemoryCache", "get_cache", "init_cache"]

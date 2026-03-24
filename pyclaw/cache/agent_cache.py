"""Agent instance cache — TTL cache for loaded agent configs."""
from pyclaw.cache.cache import TTLCache
agent_cache = TTLCache(ttl=600.0, max_size=1000)
__all__ = ["agent_cache", "TTLCache"]

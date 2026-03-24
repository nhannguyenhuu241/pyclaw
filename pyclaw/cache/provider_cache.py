"""Provider instance cache."""
from pyclaw.cache.cache import TTLCache
provider_cache = TTLCache(ttl=300.0, max_size=500)
__all__ = ["provider_cache", "TTLCache"]

"""Memory embedding cache — in-process LRU for content-hash → embedding.

Avoids re-computing embeddings for identical content within a process.
Max 1000 entries; evicts oldest on overflow (simple dict-based LRU via
insertion-order of Python dicts, Python 3.7+).
"""
from __future__ import annotations

from typing import Optional

_MAX_ENTRIES = 1000


class MemoryEmbeddingCacheMixin:
    """Cache for embeddings to avoid re-computing identical content.

    Mix into any class.  The cache is per-instance and lives in memory only.
    Thread safety is NOT guaranteed; designed for single-threaded async use.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._embedding_cache: dict[str, list[float]] = {}

    # ── public API ────────────────────────────────────────────────────────────

    def get_cached_embedding(self, content_hash: str) -> Optional[list[float]]:
        """Return cached embedding for content_hash, or None if not present."""
        return self._embedding_cache.get(content_hash)

    def cache_embedding(self, content_hash: str, embedding: list[float]) -> None:
        """Store embedding in the LRU cache, evicting oldest if at capacity."""
        if content_hash in self._embedding_cache:
            # Refresh insertion order (move to end)
            del self._embedding_cache[content_hash]
        elif len(self._embedding_cache) >= _MAX_ENTRIES:
            # Evict oldest entry (first key in insertion-ordered dict)
            oldest = next(iter(self._embedding_cache))
            del self._embedding_cache[oldest]
        self._embedding_cache[content_hash] = embedding

    def cache_size(self) -> int:
        """Return current number of cached embeddings."""
        return len(self._embedding_cache)

    def clear_cache(self) -> None:
        """Evict all cached embeddings."""
        self._embedding_cache.clear()

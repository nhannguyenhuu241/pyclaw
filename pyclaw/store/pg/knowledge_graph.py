"""Knowledge graph store — re-exports PGKnowledgeGraphStore from knowledge_graph_full."""
from __future__ import annotations

from pyclaw.store.pg.knowledge_graph_full import KGStoreExtended

# Provide the canonical public name expected by the rest of the codebase.
PGKnowledgeGraphStore = KGStoreExtended

__all__ = ["PGKnowledgeGraphStore"]

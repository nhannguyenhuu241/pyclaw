"""Knowledge graph — entity extraction, storage, traversal.

Mirrors Go's internal/knowledgegraph/.
"""
from pyclaw.knowledgegraph.store import KGStore, KGNode, KGEdge

__all__ = ["KGStore", "KGNode", "KGEdge"]

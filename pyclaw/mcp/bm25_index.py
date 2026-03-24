"""BM25 index for MCP tool search."""
from __future__ import annotations
import math
import re


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9]+", text.lower())


def _bm25_score_pair(query: str, document: str, k1: float = 1.5, b: float = 0.75) -> float:
    """Compute BM25 score between a query and a single document."""
    query_tokens = _tokenize(query)
    doc_tokens = _tokenize(document)
    if not doc_tokens or not query_tokens:
        return 0.0

    avg_dl = 50.0  # approximate average document length
    dl = len(doc_tokens)
    freq: dict[str, int] = {}
    for t in doc_tokens:
        freq[t] = freq.get(t, 0) + 1

    score = 0.0
    for term in query_tokens:
        tf = freq.get(term, 0)
        if tf == 0:
            continue
        idf = 1.0  # single-document IDF simplified
        tf_norm = (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avg_dl))
        score += idf * tf_norm
    return score


class MCPBm25Index:
    """BM25 index for fast MCP tool name/description search."""

    def __init__(self) -> None:
        self._tools: list[dict] = []

    def index(self, tools: list[dict]) -> None:
        self._tools = list(tools)

    def search(self, query: str, limit: int = 5) -> list[dict]:
        scored = []
        for tool in self._tools:
            text = f"{tool.get('name', '')} {tool.get('description', '')}"
            score = _bm25_score_pair(query, text)
            if score > 0:
                scored.append((score, tool))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [t for _, t in scored[:limit]]

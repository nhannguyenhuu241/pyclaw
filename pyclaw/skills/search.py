"""BM25 skill search — rank skills by query relevance.

Mirrors Go's internal/skills/search.go (BM25 index).
Uses a simple in-process BM25 implementation (no external dep).
rank-bm25 library is used if available; falls back to TF-IDF.
"""
from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyclaw.skills.loader import SkillMeta


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9]+", text.lower())


def _build_corpus(skills: list["SkillMeta"]) -> list[list[str]]:
    docs = []
    for s in skills:
        tokens = _tokenize(f"{s.name} {s.description} {' '.join(s.tags)} {s.content[:500]}")
        docs.append(tokens)
    return docs


def _bm25_scores(
    query_tokens: list[str],
    corpus: list[list[str]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Compute BM25 scores for each document."""
    n = len(corpus)
    if n == 0:
        return []

    avgdl = sum(len(d) for d in corpus) / n
    scores = [0.0] * n

    for term in query_tokens:
        # Document frequency
        df = sum(1 for doc in corpus if term in doc)
        if df == 0:
            continue
        idf = math.log((n - df + 0.5) / (df + 0.5) + 1)

        for i, doc in enumerate(corpus):
            tf = doc.count(term)
            if tf == 0:
                continue
            dl = len(doc)
            tf_norm = (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl))
            scores[i] += idf * tf_norm

    return scores


def bm25_search(
    query: str,
    skills: list["SkillMeta"],
    limit: int = 5,
    min_score: float = 0.1,
) -> list[tuple["SkillMeta", float]]:
    """Search skills by BM25 relevance. Returns (skill, score) pairs sorted desc."""
    if not query or not skills:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    corpus = _build_corpus(skills)
    scores = _bm25_scores(query_tokens, corpus)

    ranked = [
        (skills[i], scores[i])
        for i in range(len(skills))
        if scores[i] >= min_score
    ]
    ranked.sort(key=lambda x: x[1], reverse=True)
    return ranked[:limit]

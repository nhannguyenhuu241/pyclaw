"""Token counting and cost tracking.

Provides rough token estimation (4 chars/token) and per-model cost calculation
using pricing config from settings. Mirrors Go's telemetry/cost tracking.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pyclaw.providers.types import Usage


@dataclass
class ModelPricing:
    input_per_million: float = 0.0
    output_per_million: float = 0.0
    cache_read_per_million: float = 0.0
    cache_create_per_million: float = 0.0


def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token (BPE approximation)."""
    return max(1, len(text) // 4)


def calculate_cost(usage: Usage, pricing: Optional[ModelPricing]) -> float:
    """Calculate USD cost from token usage and pricing config. Returns 0.0 if no pricing."""
    if not pricing or not usage:
        return 0.0

    cost = (
        usage.prompt_tokens * pricing.input_per_million / 1_000_000
        + usage.completion_tokens * pricing.output_per_million / 1_000_000
        + usage.cache_read_tokens * pricing.cache_read_per_million / 1_000_000
        + usage.cache_creation_tokens * pricing.cache_create_per_million / 1_000_000
    )
    return round(cost, 8)


# Well-known model pricing (USD per million tokens, as of early 2026)
KNOWN_PRICING: dict[str, ModelPricing] = {
    "claude-opus-4-6":              ModelPricing(15.0, 75.0, 1.5, 3.75),
    "claude-sonnet-4-6":            ModelPricing(3.0, 15.0, 0.3, 3.75),
    "claude-haiku-4-5-20251001":    ModelPricing(0.8, 4.0, 0.08, 1.0),
    "gpt-4o":                       ModelPricing(2.5, 10.0),
    "gpt-4o-mini":                  ModelPricing(0.15, 0.6),
    "gemini-2.5-pro":               ModelPricing(1.25, 10.0),
    "gemini-2.0-flash":             ModelPricing(0.1, 0.4),
    "qwen3-max":                    ModelPricing(0.4, 1.2),
}


def get_pricing(model: str, custom: Optional[dict[str, ModelPricing]] = None) -> Optional[ModelPricing]:
    """Look up pricing for a model. Custom pricing overrides built-in."""
    if custom and model in custom:
        return custom[model]
    # Exact match
    if model in KNOWN_PRICING:
        return KNOWN_PRICING[model]
    # Prefix match (e.g. "claude-sonnet-4-6-..." matches "claude-sonnet-4-6")
    for known, pricing in KNOWN_PRICING.items():
        if model.startswith(known):
            return pricing
    return None

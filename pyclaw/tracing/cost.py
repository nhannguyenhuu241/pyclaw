"""LLM call cost estimation."""
from __future__ import annotations

# Cost per 1M tokens (USD) for common models
COST_PER_MILLION = {
    "claude-opus-4-6": {"input": 15.0, "output": 75.0},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0},
    "claude-haiku-4-5": {"input": 0.25, "output": 1.25},
    "gpt-4o": {"input": 2.5, "output": 10.0},
    "gpt-4o-mini": {"input": 0.15, "output": 0.6},
}

def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate cost in USD for a given model and token counts."""
    model_lower = model.lower()
    for key, costs in COST_PER_MILLION.items():
        if key in model_lower:
            return (input_tokens * costs["input"] + output_tokens * costs["output"]) / 1_000_000
    return 0.0

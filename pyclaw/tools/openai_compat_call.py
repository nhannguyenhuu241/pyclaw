"""OpenAI-compat LLM call utility."""
from __future__ import annotations
from typing import Any, Optional

async def openai_compat_chat(
    api_base: str, api_key: str, model: str,
    messages: list[dict], max_tokens: int = 2048,
) -> Optional[str]:
    """Make a simple OpenAI-compatible chat completion call."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{api_base.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception:
        return None

__all__ = ["openai_compat_call", "openai_compat_chat"]

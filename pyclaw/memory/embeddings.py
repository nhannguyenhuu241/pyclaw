"""Memory embedding provider — mirrors Go internal/memory/embeddings.go."""
from __future__ import annotations
import logging
from typing import Optional, Protocol, runtime_checkable

logger = logging.getLogger("pyclaw.memory.embeddings")


@runtime_checkable
class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


async def get_embeddings(
    texts: list[str],
    provider: Optional[EmbeddingProvider] = None,
) -> list[list[float]]:
    """Get embeddings for a list of texts."""
    if provider is None:
        # Return zero vectors as fallback
        return [[0.0] * 1536 for _ in texts]
    return await provider.embed(texts)


class OpenAIEmbeddingProvider:
    """OpenAI text-embedding provider."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small",
                 api_base: str = "https://api.openai.com/v1") -> None:
        self._api_key = api_key
        self._model = model
        self._api_base = api_base.rstrip("/")

    async def embed(self, texts: list[str]) -> list[list[float]]:
        import httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self._api_base}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()
            return [item["embedding"] for item in data["data"]]

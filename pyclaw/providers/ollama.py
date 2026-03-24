"""Ollama provider — local LLM server via OpenAI-compat endpoint.

Ollama exposes an OpenAI-compatible API at http://localhost:11434/v1.
No authentication required by default.
"""
from __future__ import annotations

from pyclaw.providers.openai_compat import OpenAICompatProvider
from pyclaw.providers.retry import DEFAULT_RETRY, RetryConfig

_DEFAULT_BASE = "http://localhost:11434/v1"
_DEFAULT_MODEL = "llama3.2"


class OllamaProvider(OpenAICompatProvider):
    def __init__(
        self,
        api_key: str = "ollama",  # Ollama accepts any non-empty key
        base_url: str = _DEFAULT_BASE,
        default_model: str = _DEFAULT_MODEL,
        retry: RetryConfig = DEFAULT_RETRY,
    ):
        super().__init__(
            api_key=api_key or "ollama",
            base_url=base_url or _DEFAULT_BASE,
            default_model=default_model or _DEFAULT_MODEL,
            provider_name="ollama",
            retry=retry,
        )

    def name(self) -> str:
        return "ollama"

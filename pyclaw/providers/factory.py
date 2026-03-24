"""Provider factory — loads providers from llm_providers DB table, decrypts API keys.

Mirrors Go's providers/registry.go pattern.
"""
from __future__ import annotations

from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.crypto import decrypt
from pyclaw.providers.anthropic import AnthropicProvider
from pyclaw.providers.claude_cli import ClaudeCLIProvider
from pyclaw.providers.codex import CodexProvider
from pyclaw.providers.dashscope import DashScopeProvider
from pyclaw.providers.gemini import GeminiProvider
from pyclaw.providers.ollama import OllamaProvider
from pyclaw.providers.openai_compat import OpenAICompatProvider
from pyclaw.providers.types import Provider


class ProviderFactory:
    def __init__(self, pool: asyncpg.Pool, encryption_key: str = "") -> None:
        self._pool = pool
        self._encryption_key = encryption_key
        self._cache: dict[str, Provider] = {}

    async def get(self, provider_name: str) -> Optional[Provider]:
        """Load a provider by name from llm_providers table."""
        if provider_name in self._cache:
            return self._cache[provider_name]

        row = await self._pool.fetchrow(
            """
            SELECT name, provider_type, api_base, api_key, settings
            FROM llm_providers
            WHERE name = $1 AND enabled = true
            """,
            provider_name,
        )
        if not row:
            return None

        provider = self._build(
            name=row["name"],
            provider_type=row["provider_type"],
            api_base=row["api_base"] or "",
            api_key_encrypted=row["api_key"] or "",
        )
        if provider:
            self._cache[provider_name] = provider
        return provider

    def _build(
        self,
        name: str,
        provider_type: str,
        api_base: str,
        api_key_encrypted: str,
    ) -> Optional[Provider]:
        api_key = ""
        if api_key_encrypted:
            try:
                api_key = decrypt(api_key_encrypted, self._encryption_key)
            except Exception:
                api_key = api_key_encrypted  # treat as plain text

        if provider_type == "anthropic":
            return AnthropicProvider(
                api_key=api_key,
                base_url=api_base or "https://api.anthropic.com/v1",
                default_model="claude-sonnet-4-6",
            )
        if provider_type == "claude_cli":
            return ClaudeCLIProvider()
        if provider_type in ("codex", "o1", "o3", "o4"):
            return CodexProvider(api_key=api_key, base_url=api_base)
        if provider_type == "dashscope":
            return DashScopeProvider(api_key=api_key, base_url=api_base)
        if provider_type == "gemini":
            return GeminiProvider(api_key=api_key, base_url=api_base)
        if provider_type == "ollama":
            return OllamaProvider(
                api_key=api_key or "ollama",
                base_url=api_base or "http://localhost:11434/v1",
            )
        # openai_compat covers OpenRouter, DeepSeek, Groq, and everything else
        return OpenAICompatProvider(
            api_key=api_key,
            base_url=api_base or "https://api.openai.com/v1",
            provider_name=name,
        )

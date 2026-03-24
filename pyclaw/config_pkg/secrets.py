"""Config masked copy — mirrors Go internal/config/config_secrets.go."""
from __future__ import annotations

import copy

from pyclaw.config_pkg.models import Settings

_MASK = "***"


def _mask(s: str) -> str:
    return _MASK if s else s


def masked_copy(cfg: Settings) -> Settings:
    """Return a deep copy of Settings with all secret fields masked.

    Used by config.get WS method to avoid exposing secrets to clients.
    """
    c = copy.deepcopy(cfg)

    # Provider API keys
    for pc in [
        c.providers.anthropic, c.providers.openai, c.providers.openrouter,
        c.providers.groq, c.providers.gemini, c.providers.deepseek,
        c.providers.mistral, c.providers.xai, c.providers.minimax,
        c.providers.cohere, c.providers.perplexity, c.providers.dashscope,
        c.providers.bailian, c.providers.zai, c.providers.zai_coding,
        c.providers.ollama_cloud,
    ]:
        if pc.api_key:
            pc.api_key = _MASK

    # Gateway token
    if c.gateway.token:
        c.gateway.token = _MASK

    # Channel secrets
    if c.channels.telegram.token:
        c.channels.telegram.token = _MASK
    if c.channels.telegram.stt_api_key:
        c.channels.telegram.stt_api_key = _MASK
    if c.channels.discord.token:
        c.channels.discord.token = _MASK
    if c.channels.slack.bot_token:
        c.channels.slack.bot_token = _MASK
    if c.channels.slack.app_token:
        c.channels.slack.app_token = _MASK
    if c.channels.slack.signing_secret:
        c.channels.slack.signing_secret = _MASK
    if c.channels.feishu.app_secret:
        c.channels.feishu.app_secret = _MASK
    if c.channels.feishu.encrypt_key:
        c.channels.feishu.encrypt_key = _MASK
    if c.channels.feishu.verification_token:
        c.channels.feishu.verification_token = _MASK
    if c.channels.zalo.token:
        c.channels.zalo.token = _MASK
    if c.channels.zalo.app_secret:
        c.channels.zalo.app_secret = _MASK
    if c.channels.zalo.webhook_secret:
        c.channels.zalo.webhook_secret = _MASK
    if c.channels.zalo_personal.cookie:
        c.channels.zalo_personal.cookie = _MASK
    if c.channels.whatsapp.access_token:
        c.channels.whatsapp.access_token = _MASK
    if c.channels.whatsapp.webhook_secret:
        c.channels.whatsapp.webhook_secret = _MASK

    # TTS key
    if c.tts.api_key:
        c.tts.api_key = _MASK

    # DB DSN — always mask
    c.database.postgres_dsn = _MASK if c.database.postgres_dsn else ""
    c.database.redis_dsn = _MASK if c.database.redis_dsn else ""

    # Encryption key
    c.encryption_key = _MASK if c.encryption_key else ""

    return c

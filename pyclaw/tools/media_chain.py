"""Provider priority chain for media tools.

Mirrors Go's internal/tools/media_provider_chain.go.
Resolves the best available provider for a given task (vision, audio, etc.)
from a configured provider registry (DB-backed).
"""
from __future__ import annotations

from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.media_chain")

# Provider priority for vision tasks (image reading)
VISION_PRIORITY = ["openrouter", "gemini", "anthropic", "dashscope", "openai"]
VISION_MODELS = {
    "openrouter": "google/gemini-2.5-flash",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-opus-4-5",
    "dashscope": "qwen-vl-plus",
    "openai": "gpt-4o",
}

# Provider priority for audio transcription
AUDIO_PRIORITY = ["openai", "openrouter", "groq"]
AUDIO_MODELS = {
    "openai": "whisper-1",
    "openrouter": "openai/whisper-1",
    "groq": "whisper-large-v3",
}

# Provider priority for image generation
IMAGE_GEN_PRIORITY = ["openrouter", "openai", "dashscope", "gemini"]
IMAGE_GEN_MODELS = {
    "openrouter": "black-forest-labs/flux-schnell",
    "openai": "dall-e-3",
    "dashscope": "wanx-v1",
    "gemini": "imagen-3.0-generate-002",
}

# Provider priority for audio generation (TTS/music)
AUDIO_GEN_PRIORITY = ["openai", "elevenlabs", "minimax"]
AUDIO_GEN_MODELS = {
    "openai": "tts-1",
    "elevenlabs": "eleven_monolingual_v1",
    "minimax": "speech-01",
}


async def resolve_provider(pool, encryption_key: str, priority: list[str], models: dict[str, str]) -> tuple:
    """Try providers in priority order; return (provider, model) for first available.

    Returns (None, None) if no provider is configured.
    """
    from pyclaw.providers.factory import ProviderFactory
    factory = ProviderFactory(pool, encryption_key)
    for name in priority:
        try:
            provider = await factory.get(name)
            if provider:
                return provider, models.get(name, "")
        except Exception:
            continue
    return None, None


def media_output_path(workspace: str, ext: str) -> str:
    """Generate a unique output path for generated media."""
    import uuid
    from pathlib import Path
    workspace_path = Path(workspace).expanduser()
    workspace_path.mkdir(parents=True, exist_ok=True)
    filename = f"goclaw_gen_{uuid.uuid4().hex[:12]}.{ext}"
    return str(workspace_path / filename)

"""Telegram speech-to-text — transcribe voice messages via Whisper.

Mirrors Go's internal/channels/telegram/stt.go.
Downloads voice message from Telegram, transcribes via audio provider.
"""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from pyclaw.channels.telegram import TelegramChannel

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.telegram_stt")


async def transcribe_voice(
    channel: "TelegramChannel",
    file_id: str,
    language: str = "",
    pool=None,
    encryption_key: str = "",
) -> Optional[str]:
    """Download voice message from Telegram and transcribe using Whisper.

    Returns transcript text or None on failure.
    """
    if not channel._client:
        return None

    # Download voice file from Telegram
    voice_bytes = await channel._download_file(file_id)
    if not voice_bytes:
        logger.warning("telegram_stt.download_failed", file_id=file_id)
        return None

    # Use ReadAudioTool's transcription logic
    try:
        import io
        import httpx
        from pyclaw.providers.factory import ProviderFactory
        from pyclaw.tools.media_read import _AUDIO_PRIORITY, _AUDIO_MODELS

        if not pool:
            try:
                from pyclaw import db as db_module
                pool = db_module.get()
            except Exception:
                return None

        factory = ProviderFactory(pool, encryption_key)
        provider = None
        model = ""
        for name in _AUDIO_PRIORITY:
            provider = await factory.get(name)
            if provider:
                model = _AUDIO_MODELS.get(name, "whisper-1")
                break

        if not provider:
            logger.debug("telegram_stt.no_provider")
            return None

        api_base = getattr(provider, "_base_url", "https://api.openai.com/v1")
        api_key = getattr(provider, "_api_key", "")

        async with httpx.AsyncClient(timeout=120.0) as client:
            files = {"file": ("voice.ogg", io.BytesIO(voice_bytes), "audio/ogg")}
            data = {"model": model}
            if language:
                data["language"] = language
            resp = await client.post(
                f"{api_base}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files=files,
                data=data,
            )
            resp.raise_for_status()
            transcript = resp.json().get("text", "").strip()
            if transcript:
                logger.info("telegram_stt.transcribed", chars=len(transcript))
            return transcript or None

    except Exception as exc:
        logger.warning("telegram_stt.failed", file_id=file_id, error=str(exc))
        return None

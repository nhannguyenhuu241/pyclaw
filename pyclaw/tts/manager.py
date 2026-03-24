"""TTS Manager + provider implementations.

Mirrors Go's internal/tts/manager.go.
"""
from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Optional

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tts")


class TTSProvider(ABC):
    """Base TTS provider interface."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    async def synthesize(self, text: str, voice: str = "", **kwargs) -> bytes:
        """Synthesize text to audio bytes (MP3 or PCM depending on provider)."""


# ── OpenAI TTS ────────────────────────────────────────────────────────────────

class OpenAITTS(TTSProvider):
    """OpenAI TTS API (tts-1 / tts-1-hd)."""

    def __init__(self, api_key: str, model: str = "tts-1", base_url: str = "") -> None:
        self._api_key = api_key
        self._model = model
        self._base = base_url or "https://api.openai.com/v1"

    @property
    def name(self) -> str:
        return "openai"

    async def synthesize(self, text: str, voice: str = "alloy", **kwargs) -> bytes:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base}/audio/speech",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": text, "voice": voice or "alloy"},
                timeout=30.0,
            )
            resp.raise_for_status()
            return resp.content


# ── ElevenLabs TTS ────────────────────────────────────────────────────────────

class ElevenLabsTTS(TTSProvider):
    """ElevenLabs TTS API."""

    def __init__(self, api_key: str, model_id: str = "eleven_monolingual_v1") -> None:
        self._api_key = api_key
        self._model_id = model_id

    @property
    def name(self) -> str:
        return "elevenlabs"

    async def synthesize(self, text: str, voice: str = "21m00Tcm4TlvDq8ikWAM", **kwargs) -> bytes:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                headers={"xi-api-key": self._api_key},
                json={
                    "text": text,
                    "model_id": self._model_id,
                    "voice_settings": {"stability": 0.5, "similarity_boost": 0.5},
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            return resp.content


# ── Edge TTS ──────────────────────────────────────────────────────────────────

class EdgeTTS(TTSProvider):
    """Microsoft Edge TTS (edge-tts library)."""

    @property
    def name(self) -> str:
        return "edge"

    async def synthesize(self, text: str, voice: str = "en-US-AriaNeural", **kwargs) -> bytes:
        try:
            import edge_tts  # type: ignore
        except ImportError:
            raise RuntimeError("edge-tts not installed — pip install edge-tts")

        import io
        communicate = edge_tts.Communicate(text, voice)
        audio_chunks = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        return b"".join(audio_chunks)


# ── MiniMax TTS ───────────────────────────────────────────────────────────────

class MiniMaxTTS(TTSProvider):
    """MiniMax TTS API."""

    def __init__(self, api_key: str, group_id: str) -> None:
        self._api_key = api_key
        self._group_id = group_id

    @property
    def name(self) -> str:
        return "minimax"

    async def synthesize(self, text: str, voice: str = "male-qn-qingse", **kwargs) -> bytes:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"https://api.minimax.chat/v1/t2a_v2?GroupId={self._group_id}",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": "speech-01",
                    "text": text,
                    "voice_setting": {"voice_id": voice, "speed": 1.0, "vol": 1.0, "pitch": 0},
                    "audio_setting": {"audio_sample_rate": 32000, "bitrate": 128000, "format": "mp3"},
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            data = resp.json()
            # MiniMax returns audio as hex-encoded string
            audio_hex = data.get("data", {}).get("audio", "")
            if audio_hex:
                return bytes.fromhex(audio_hex)
            raise RuntimeError(f"MiniMax TTS: no audio in response")


# ── TTS Manager ───────────────────────────────────────────────────────────────

class TTSManager:
    """Manages TTS providers and routes synthesis requests."""

    def __init__(self) -> None:
        self._providers: dict[str, TTSProvider] = {}

    def register(self, provider: TTSProvider) -> None:
        self._providers[provider.name] = provider

    def get(self, name: str) -> Optional[TTSProvider]:
        return self._providers.get(name)

    async def synthesize(
        self, provider_name: str, text: str, voice: str = "", **kwargs
    ) -> bytes:
        provider = self._providers.get(provider_name)
        if not provider:
            raise ValueError(f"TTS provider '{provider_name}' not configured")
        return await provider.synthesize(text, voice=voice, **kwargs)

    def available(self) -> list[str]:
        return list(self._providers.keys())


# ── Singleton ─────────────────────────────────────────────────────────────────

_manager: Optional[TTSManager] = None


def get_tts_manager() -> Optional[TTSManager]:
    return _manager


def init_tts_manager() -> TTSManager:
    global _manager
    _manager = TTSManager()
    return _manager

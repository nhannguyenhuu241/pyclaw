"""ElevenLabs TTS provider."""
from __future__ import annotations
import logging

import httpx

from pyclaw.tts.types import TTSProvider, TTSRequest

logger = logging.getLogger("pyclaw.tts.elevenlabs")
_BASE = "https://api.elevenlabs.io/v1"


class ElevenLabsTTS(TTSProvider):
    def __init__(self, api_key: str, default_voice_id: str = "21m00Tcm4TlvDq8ikWAM"):
        self._api_key = api_key
        self._default_voice = default_voice_id

    @property
    def name(self) -> str:
        return "elevenlabs"

    async def synthesize(self, req: TTSRequest) -> bytes:
        voice_id = req.voice or self._default_voice
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{_BASE}/text-to-speech/{voice_id}",
                headers={"xi-api-key": self._api_key, "Content-Type": "application/json"},
                json={
                    "text": req.text,
                    "model_id": req.model or "eleven_monolingual_v1",
                    "voice_settings": {"stability": 0.5, "similarity_boost": 0.5},
                },
            )
            resp.raise_for_status()
            return resp.content

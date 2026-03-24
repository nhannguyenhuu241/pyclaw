"""OpenAI TTS provider."""
from __future__ import annotations
import logging

import httpx

from pyclaw.tts.types import TTSProvider, TTSRequest

logger = logging.getLogger("pyclaw.tts.openai")


class OpenAITTS(TTSProvider):
    def __init__(self, api_key: str, api_base: str = "https://api.openai.com/v1"):
        self._api_key = api_key
        self._api_base = api_base.rstrip("/")

    @property
    def name(self) -> str:
        return "openai"

    async def synthesize(self, req: TTSRequest) -> bytes:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self._api_base}/audio/speech",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": req.model or "tts-1",
                    "input": req.text,
                    "voice": req.voice or "alloy",
                    "response_format": req.output_format or "mp3",
                    "speed": req.speed,
                },
            )
            resp.raise_for_status()
            return resp.content

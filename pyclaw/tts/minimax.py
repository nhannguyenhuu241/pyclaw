"""MiniMax TTS provider."""
from __future__ import annotations
import base64
import logging

import httpx

from pyclaw.tts.types import TTSProvider, TTSRequest

logger = logging.getLogger("pyclaw.tts.minimax")
_BASE = "https://api.minimax.chat/v1"


class MiniMaxTTS(TTSProvider):
    def __init__(self, api_key: str, group_id: str = ""):
        self._api_key = api_key
        self._group_id = group_id

    @property
    def name(self) -> str:
        return "minimax"

    async def synthesize(self, req: TTSRequest) -> bytes:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{_BASE}/text_to_speech",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "text": req.text,
                    "model": req.model or "speech-01-turbo",
                    "voice_id": req.voice or "male-qn-qingse",
                    "speed": req.speed,
                    "vol": 1.0,
                    "pitch": 0,
                    "audio_sample_rate": 24000,
                    "bitrate": 128000,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            audio_b64 = data.get("audio_file", "")
            if audio_b64:
                return base64.b64decode(audio_b64)
            return b""

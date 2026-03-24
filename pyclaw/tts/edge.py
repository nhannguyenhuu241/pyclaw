"""Edge TTS provider (Microsoft free TTS via edge-tts)."""
from __future__ import annotations
import logging

from pyclaw.tts.types import TTSProvider, TTSRequest

logger = logging.getLogger("pyclaw.tts.edge")


class EdgeTTS(TTSProvider):
    """Microsoft Edge TTS (free, no API key required)."""

    def __init__(self, default_voice: str = "en-US-AriaNeural"):
        self._default_voice = default_voice

    @property
    def name(self) -> str:
        return "edge"

    async def synthesize(self, req: TTSRequest) -> bytes:
        voice = req.voice or self._default_voice
        try:
            import edge_tts
            comm = edge_tts.Communicate(req.text, voice)
            audio_bytes = b""
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    audio_bytes += chunk["data"]
            return audio_bytes
        except ImportError:
            raise RuntimeError("edge-tts not installed: pip install edge-tts")

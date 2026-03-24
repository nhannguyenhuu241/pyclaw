"""TTS types — mirrors Go internal/tts/types.go."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class TTSRequest:
    text: str
    voice: str = "alloy"
    model: str = ""
    language: str = ""
    speed: float = 1.0
    output_format: str = "mp3"


@dataclass
class TTSResponse:
    audio_data: bytes = b""
    content_type: str = "audio/mpeg"
    duration_ms: int = 0
    provider: str = ""


class TTSProvider:
    """Base class for TTS providers."""

    @property
    def name(self) -> str:
        raise NotImplementedError

    async def synthesize(self, req: TTSRequest) -> bytes:
        raise NotImplementedError

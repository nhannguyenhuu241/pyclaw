"""Create audio tool — TTS with multiple provider support."""
from __future__ import annotations

import os
from typing import Any, Optional


class CreateAudioTool:
    """Generate audio from text using TTS providers."""

    @property
    def name(self) -> str:
        return "create_audio"

    @property
    def description(self) -> str:
        return "Convert text to speech audio using TTS."

    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Text to convert to speech",
                },
                "voice": {
                    "type": "string",
                    "description": "Voice name/ID",
                },
                "provider": {
                    "type": "string",
                    "description": "TTS provider: openai, elevenlabs, edge",
                },
                "output_path": {
                    "type": "string",
                    "description": "Output file path",
                },
            },
            "required": ["text"],
        }

    async def execute(self, args: dict[str, Any]) -> str:
        text = str(args.get("text", ""))
        voice = str(args.get("voice") or "alloy")
        provider = str(args.get("provider") or "openai")
        output_path = str(args.get("output_path") or "")

        if not text:
            return "Error: text is required"

        # Try to use configured TTS
        try:
            from pyclaw.tts.manager import create_audio_bytes  # type: ignore[import]

            audio_bytes = await create_audio_bytes(text, voice=voice, provider=provider)
            if audio_bytes and output_path:
                os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
                with open(output_path, "wb") as f:
                    f.write(audio_bytes)
                return f"Audio saved to: {output_path}"
            elif audio_bytes:
                import tempfile

                tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
                tmp.write(audio_bytes)
                tmp.close()
                return f"Audio saved to: {tmp.name}"
        except ImportError:
            pass
        except Exception as exc:
            return f"Error generating audio: {exc}"

        return "Audio generation not configured. Set up TTS provider in config."

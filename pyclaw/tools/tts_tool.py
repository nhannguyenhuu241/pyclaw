"""TTS tool — text-to-speech via pyclaw TTS manager.

Mirrors Go's internal/tools/tts.go.
Wraps pyclaw/tts/manager.py and saves output to workspace.
"""
from __future__ import annotations

from typing import Any

from pyclaw.tools.registry import ToolResult


class TtsTool:
    """Convert text to speech audio, save to workspace, return MEDIA:{path}."""

    def __init__(self, tts_manager=None, workspace: str = ".") -> None:
        self._mgr = tts_manager
        self._workspace = workspace

    def tool_name(self) -> str:
        return "tts"

    def tool_description(self) -> str:
        return "Convert text to speech audio. Returns MEDIA:{path} to the generated audio file."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string", "description": "Text to speak"},
                "voice": {"type": "string", "description": "Voice name (provider-specific)"},
                "provider": {"type": "string", "description": "TTS provider: openai, elevenlabs, edge, minimax"},
                "speed": {"type": "number", "description": "Speed multiplier (0.5-2.0)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        text = str(arguments.get("text") or "")
        voice = str(arguments.get("voice") or "")
        provider_name = str(arguments.get("provider") or "")
        speed = float(arguments.get("speed") or 1.0)
        workspace = context.get("workspace") or self._workspace

        if not text:
            return ToolResult.error("text is required")

        mgr = self._mgr
        if mgr is None:
            try:
                from pyclaw.tts import get_tts_manager
                mgr = get_tts_manager()
            except Exception:
                pass

        if not mgr or not mgr.available():
            return ToolResult.error(
                "No TTS provider configured. "
                "Configure OpenAI, ElevenLabs, Edge, or MiniMax TTS in the gateway config."
            )

        # Pick provider
        available = mgr.available()
        if provider_name and provider_name in available:
            use_provider = provider_name
        else:
            use_provider = available[0]

        try:
            audio_bytes = await mgr.synthesize(use_provider, text, voice=voice, speed=speed)
        except Exception as exc:
            return ToolResult.error(f"TTS synthesis failed: {exc}")

        # Save to workspace
        import uuid
        from pathlib import Path
        wp = Path(workspace).expanduser()
        wp.mkdir(parents=True, exist_ok=True)
        filename = f"goclaw_tts_{uuid.uuid4().hex[:8]}.mp3"
        out_path = wp / filename
        out_path.write_bytes(audio_bytes)

        return ToolResult.ok(f"MEDIA:{out_path}")

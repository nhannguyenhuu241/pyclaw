"""TTS — Text-to-Speech providers.

Mirrors Go's internal/tts/.
Providers: openai, elevenlabs, edge, minimax
"""
from pyclaw.tts.manager import TTSManager, TTSProvider, get_tts_manager, init_tts_manager

__all__ = ["TTSManager", "TTSProvider", "get_tts_manager", "init_tts_manager"]

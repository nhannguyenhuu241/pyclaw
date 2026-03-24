"""Gemini file API re-export."""
try:
    from pyclaw.tools.gemini_file import upload_file_to_gemini
except ImportError:
    upload_file_to_gemini = None
__all__ = ["upload_file_to_gemini"]

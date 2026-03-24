"""Create video tool re-export."""
try:
    from pyclaw.tools.media_gen import CreateVideoTool
except ImportError:
    from pyclaw.tools.create_audio import CreateAudioTool as CreateVideoTool
__all__ = ["CreateVideoTool"]

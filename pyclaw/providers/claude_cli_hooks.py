"""Claude CLI hooks (pre/post execution) — stub."""
from typing import Callable, Optional
PreHook = Callable[[dict], Optional[dict]]
PostHook = Callable[[dict], None]
__all__ = ["PreHook", "PostHook"]

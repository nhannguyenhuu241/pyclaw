"""Agent media tool routing — route media attachments to appropriate tools.

Mirrors Go's internal/agent/media_tool_routing.go + media.go.

When a user sends an image/audio/video attachment, the agent loop
automatically routes it to the appropriate read_* tool.
"""
from __future__ import annotations

from typing import Any, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.media_routing")


def should_use_read_image_tool(builtin_tool_settings: Optional[dict]) -> bool:
    """Check if read_image tool has a dedicated vision provider configured.

    When True, images should NOT be attached inline to main LLM — instead
    the agent uses the read_image tool which routes to the vision provider.
    """
    if not builtin_tool_settings:
        return False
    cfg = builtin_tool_settings.get("read_image")
    if not cfg:
        return False
    # Handle both flat {"provider": "X"} and chain {"providers": [...]}
    if isinstance(cfg, dict):
        if cfg.get("provider"):
            return True
        providers = cfg.get("providers", [])
        if isinstance(providers, list):
            return any(p.get("provider") and p.get("enabled", True) for p in providers)
    return False


def extract_media_from_message(message: Any) -> list[dict]:
    """Extract media attachments from a message object.

    Returns list of: {"type": "image|audio|video|document", "data": bytes, "url": str, "mime": str}
    """
    if not hasattr(message, "attachments"):
        return []
    attachments = message.attachments or []
    media = []
    for att in attachments:
        if isinstance(att, dict) and att.get("type"):
            media.append(att)
    return media


def build_media_tool_calls(media_items: list[dict], workspace: str = ".") -> list[dict]:
    """Build tool call specifications for media items.

    Returns list of {"tool": "read_image"|"read_audio"|..., "args": {...}}
    """
    tool_calls = []
    for item in media_items:
        media_type = item.get("type", "")
        if "image" in media_type:
            tool_calls.append({"tool": "read_image", "args": {
                "source": item.get("url") or item.get("path") or "",
                "prompt": "Describe this image in detail.",
            }})
        elif "audio" in media_type:
            tool_calls.append({"tool": "read_audio", "args": {
                "source": item.get("url") or item.get("path") or "",
            }})
        elif "video" in media_type:
            tool_calls.append({"tool": "read_video", "args": {
                "source": item.get("url") or item.get("path") or "",
            }})
        elif any(ext in media_type for ext in ("pdf", "doc", "text")):
            tool_calls.append({"tool": "read_document", "args": {
                "source": item.get("url") or item.get("path") or "",
            }})
    return tool_calls


async def route_media_to_tools(
    media_items: list[dict],
    tool_registry: Any,
    context: dict,
) -> str:
    """Execute media read tools and return combined description text."""
    if not media_items or not tool_registry:
        return ""

    tool_calls = build_media_tool_calls(media_items, context.get("workspace", "."))
    results = []
    for call in tool_calls:
        tool = tool_registry.get(call["tool"])
        if tool:
            try:
                result = await tool.execute(call["args"], context)
                if not result.is_error and result.content:
                    results.append(result.content)
            except Exception as exc:
                logger.debug("media_routing.tool_failed", tool=call["tool"], error=str(exc))
    return "\n\n".join(results)

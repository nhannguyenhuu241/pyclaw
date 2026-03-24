"""Agent loop media handling — attach media descriptions to messages."""
from __future__ import annotations


async def inject_media_context(
    messages: list[dict],
    attachments: list[dict],
    tools: list,
    workspace: str = "",
    user_id: str = "",
) -> list[dict]:
    """Process media attachments and inject descriptions into messages.

    Returns updated messages list with media context added.
    """
    from pyclaw.agent.media_routing import route_media_to_tools

    if not attachments or not tools:
        return messages

    context = {"workspace": workspace, "user_id": user_id}
    description = await route_media_to_tools(attachments, tools, context)

    if description and messages:
        # Append media description to last user message
        last = messages[-1]
        if last.get("role") == "user":
            existing = last.get("content", "")
            if isinstance(existing, str):
                last = dict(last)
                last["content"] = existing + "\n\n[Media:]\n" + description
                messages = messages[:-1] + [last]
    return messages

"""Feishu inbound event parsing.

Mirrors Go's internal/channels/feishu/bot_parse.go + larkevents.go.
Converts raw Feishu event payloads into normalized InboundMessage objects.
"""
from __future__ import annotations

import json
from typing import Optional

from pyclaw.channels.protocol import InboundMessage
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.feishu_parse")

# Feishu event type constants
EVENT_MESSAGE_RECEIVE = "im.message.receive_v1"
EVENT_REACTION_CREATED = "im.message.reaction.created_v1"
EVENT_CARD_ACTION = "card.action.trigger"
EVENT_BOT_ADDED = "im.chat.member.bot.added_v1"


def parse_event(channel_name: str, data: dict) -> Optional[InboundMessage]:
    """Route Feishu webhook event to appropriate parser. Returns InboundMessage or None."""
    # Handle v1 event envelope
    event_type = (
        data.get("header", {}).get("event_type")
        or data.get("type")
        or ""
    )
    event = data.get("event", {})

    if event_type == EVENT_MESSAGE_RECEIVE:
        return _parse_message(channel_name, event)
    elif event_type == EVENT_CARD_ACTION:
        return _parse_card_action(channel_name, data)
    elif event_type == EVENT_REACTION_CREATED:
        return _parse_reaction(channel_name, event)
    return None


def _parse_message(channel_name: str, event: dict) -> Optional[InboundMessage]:
    """Parse im.message.receive_v1 event."""
    msg = event.get("message", {})
    sender = event.get("sender", {})
    sender_id = sender.get("sender_id", {})

    chat_id = msg.get("chat_id", "")
    user_id = sender_id.get("open_id", "") or sender_id.get("user_id", "")
    message_id = msg.get("message_id", "")
    msg_type = msg.get("message_type", "text")
    chat_type = msg.get("chat_type", "p2p")

    text = ""
    attachments = []

    try:
        content_raw = msg.get("content", "{}")
        content = json.loads(content_raw) if isinstance(content_raw, str) else content_raw

        if msg_type == "text":
            text = content.get("text", "")
            # Strip @mentions from text
            if "@_user_" in text or "@_all" in text:
                text = _strip_mentions(text)

        elif msg_type == "post":
            # Rich text: extract all text parts
            post = content.get("post", {})
            parts = post.get("zh_cn", post.get("en_us", {})).get("content", [])
            lines = []
            for block in parts:
                if isinstance(block, list):
                    line_parts = []
                    for elem in block:
                        if isinstance(elem, dict):
                            if elem.get("tag") == "text":
                                line_parts.append(elem.get("text", ""))
                            elif elem.get("tag") == "at":
                                line_parts.append(f"@{elem.get('user_name', '')}")
                            elif elem.get("tag") == "a":
                                line_parts.append(f"[{elem.get('text', '')}]({elem.get('href', '')})")
                    lines.append("".join(line_parts))
            text = "\n".join(lines)

        elif msg_type == "image":
            image_key = content.get("image_key", "")
            text = f"[image:{image_key}]"
            if image_key:
                attachments.append({"type": "image", "file_key": image_key})

        elif msg_type in ("file", "audio", "media"):
            file_key = content.get("file_key", "")
            file_name = content.get("file_name", "")
            text = f"[{msg_type}:{file_name or file_key}]"
            if file_key:
                attachments.append({"type": msg_type, "file_key": file_key, "name": file_name})

        elif msg_type == "sticker":
            text = "[sticker]"

    except Exception as exc:
        logger.warning("feishu.parse_content_failed", error=str(exc))
        text = "[unparseable message]"

    if not text and not attachments:
        return None

    return InboundMessage(
        channel=channel_name,
        chat_id=chat_id,
        user_id=user_id,
        username=sender.get("sender_id", {}).get("user_id", ""),
        text=text,
        message_id=message_id,
        thread_id=msg.get("root_id", ""),
        attachments=attachments,
        metadata={
            "chat_type": chat_type,
            "msg_type": msg_type,
            "feishu_chat_id": chat_id,
        },
    )


def _parse_card_action(channel_name: str, data: dict) -> Optional[InboundMessage]:
    """Parse card.action.trigger event (button click callback)."""
    action = data.get("action", {})
    open_id = data.get("open_id", "")
    chat_id = action.get("tag", "") or data.get("open_chat_id", "")

    action_value = action.get("value", {})
    action_name = action_value.get("action", "")
    text = f"[card_action:{action_name}]"

    return InboundMessage(
        channel=channel_name,
        chat_id=chat_id,
        user_id=open_id,
        username="",
        text=text,
        message_id=data.get("open_message_id", ""),
        metadata={"card_action": action_value, "type": "card_action"},
    )


def _parse_reaction(channel_name: str, event: dict) -> Optional[InboundMessage]:
    """Parse im.message.reaction.created_v1 event."""
    return InboundMessage(
        channel=channel_name,
        chat_id=event.get("message_id", ""),
        user_id=event.get("user_id", {}).get("open_id", ""),
        username="",
        text=f"[reaction:{event.get('reaction_type', {}).get('emoji_type', '')}]",
        message_id=event.get("message_id", ""),
        metadata={"type": "reaction"},
    )


def _strip_mentions(text: str) -> str:
    """Remove Feishu @mention tokens from text."""
    import re
    return re.sub(r"@_user_\S+|@_all", "", text).strip()


def verify_event_signature(app_secret: str, timestamp: str, nonce: str, body: str, signature: str) -> bool:
    """Verify Feishu webhook event signature."""
    import hashlib
    target = f"{timestamp}{nonce}{app_secret}{body}"
    expected = hashlib.sha256(target.encode()).hexdigest()
    import hmac
    return hmac.compare_digest(expected, signature)


def handle_challenge(data: dict) -> Optional[str]:
    """Handle Feishu webhook challenge verification. Returns challenge value or None."""
    if data.get("type") == "url_verification":
        return data.get("challenge")
    return None

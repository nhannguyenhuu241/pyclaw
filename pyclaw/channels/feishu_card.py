"""Feishu interactive card builder.

Mirrors Go's internal/channels/feishu/card.go + card_builder.go.
Fluent API for building Feishu interactive message cards.
"""
from __future__ import annotations

from typing import Any


class FeishuCard:
    """Fluent builder for Feishu interactive message cards."""

    def __init__(self) -> None:
        self._config: dict[str, Any] = {}
        self._header: dict = {}
        self._elements: list = []

    def header(self, title: str, template: str = "blue") -> "FeishuCard":
        self._header = {
            "template": template,
            "title": {"tag": "plain_text", "content": title},
        }
        return self

    def text(self, content: str, is_markdown: bool = False) -> "FeishuCard":
        tag = "markdown" if is_markdown else "plain_text"
        self._elements.append({
            "tag": "div",
            "text": {"tag": tag, "content": content},
        })
        return self

    def button(self, label: str, action: str, style: str = "default", value: dict | None = None) -> "FeishuCard":
        """Add a button that triggers a callback with action data."""
        if not self._elements or self._elements[-1].get("tag") != "action":
            self._elements.append({"tag": "action", "actions": []})
        self._elements[-1]["actions"].append({
            "tag": "button",
            "text": {"tag": "plain_text", "content": label},
            "type": style,
            "value": {"action": action, **(value or {})},
        })
        return self

    def divider(self) -> "FeishuCard":
        self._elements.append({"tag": "hr"})
        return self

    def image(self, image_key: str, alt: str = "") -> "FeishuCard":
        self._elements.append({
            "tag": "img",
            "img_key": image_key,
            "alt": {"tag": "plain_text", "content": alt},
        })
        return self

    def note(self, text: str) -> "FeishuCard":
        self._elements.append({
            "tag": "note",
            "elements": [{"tag": "plain_text", "content": text}],
        })
        return self

    def build(self) -> dict:
        """Build and return the card dict ready for API call."""
        card: dict[str, Any] = {
            "schema": "2.0",
            "body": {"elements": self._elements},
        }
        if self._header:
            card["header"] = self._header
        if self._config:
            card["config"] = self._config
        return card


def text_card(title: str, body: str, color: str = "blue") -> dict:
    """Quick helper: simple text card with title and body."""
    return FeishuCard().header(title, color).text(body, is_markdown=True).build()


def confirm_card(title: str, body: str, confirm_label: str = "Confirm", cancel_label: str = "Cancel", confirm_action: str = "confirm") -> dict:
    """Quick helper: confirmation card with two buttons."""
    return (
        FeishuCard()
        .header(title, "orange")
        .text(body)
        .button(confirm_label, confirm_action, style="primary")
        .button(cancel_label, "cancel", style="default")
        .build()
    )

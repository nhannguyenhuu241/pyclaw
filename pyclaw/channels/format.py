"""Markdown → platform format converters + content chunking.

Mirrors Go's internal/channels/telegram/format.go and similar files.
"""
from __future__ import annotations

import re


# ── Telegram HTML ─────────────────────────────────────────────────────────────

def md_to_telegram(text: str) -> str:
    """Convert markdown to Telegram HTML (supported tags: <b>, <i>, <code>, <pre>)."""
    if not text:
        return text

    # Escape HTML entities first
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # Code blocks (``` ... ```)
    text = re.sub(
        r"```(\w*)\n?(.*?)```",
        lambda m: f"<pre>{m.group(2)}</pre>",
        text,
        flags=re.DOTALL,
    )

    # Inline code
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)

    # Bold **text** or __text__
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)

    # Italic *text* or _text_
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
    text = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", text)

    # Strikethrough ~~text~~
    text = re.sub(r"~~(.+?)~~", r"<s>\1</s>", text)

    # Links [text](url)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', text)

    return text


# ── Discord Markdown ──────────────────────────────────────────────────────────

def md_to_discord(text: str) -> str:
    """Discord uses its own markdown variant — pass through mostly unchanged.

    Discord supports: **bold**, *italic*, ~~strike~~, `code`, ```blocks```, [text](url) as plain.
    """
    if not text:
        return text
    # Links: Discord doesn't auto-render markdown links, show as "text (url)"
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1 (\2)", text)
    return text


# ── Slack mrkdwn ─────────────────────────────────────────────────────────────

def md_to_slack(text: str) -> str:
    """Convert markdown to Slack mrkdwn format."""
    if not text:
        return text

    # Code blocks (triple backtick — already valid Slack syntax, normalize)
    text = re.sub(
        r"```(\w*)\n?(.*?)```",
        lambda m: f"```{m.group(2)}```",
        text,
        flags=re.DOTALL,
    )

    # Bold **text** or __text__ → *text*  (Slack bold uses single *)
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    text = re.sub(r"__(.+?)__", r"*\1*", text)

    # Italic _text_ stays as _text_ (Slack italic — no conversion needed)
    # Note: we do NOT convert *text* → _text_ as that would clobber bold output above

    # Strikethrough ~~text~~ → ~text~
    text = re.sub(r"~~(.+?)~~", r"~\1~", text)

    # Links [text](url) → <url|text>
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"<\2|\1>", text)

    return text


# ── Feishu/Lark rich text ─────────────────────────────────────────────────────

def md_to_feishu(text: str) -> str:
    """Convert markdown to plain text for Feishu (basic stripping)."""
    if not text:
        return text
    # Strip markdown formatting for Feishu plain text
    text = re.sub(r"```.*?```", lambda m: m.group(0).strip("`"), text, flags=re.DOTALL)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    text = re.sub(r"~~(.+?)~~", r"\1", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1 (\2)", text)
    return text


# ── Content chunking ──────────────────────────────────────────────────────────

def chunk_text(text: str, max_len: int = 4096) -> list[str]:
    """Split text into chunks ≤ max_len, preferring paragraph/sentence breaks."""
    if not text or not text.strip():
        return []
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    while text:
        if len(text) <= max_len:
            chunks.append(text)
            break

        # Try to split at paragraph boundary
        split_at = text.rfind("\n\n", 0, max_len)
        if split_at > 0:
            chunks.append(text[:split_at])
            text = text[split_at + 2:]
            continue

        # Try newline
        split_at = text.rfind("\n", 0, max_len)
        if split_at > 0:
            chunks.append(text[:split_at])
            text = text[split_at + 1:]
            continue

        # Try sentence boundary
        split_at = text.rfind(". ", 0, max_len)
        if split_at > 0:
            chunks.append(text[:split_at + 1])
            text = text[split_at + 2:]
            continue

        # Hard split
        chunks.append(text[:max_len])
        text = text[max_len:]

    return [c for c in chunks if c and c.strip()]


# Platform-specific max message sizes
TELEGRAM_MAX = 4096
DISCORD_MAX = 2000
SLACK_MAX = 3000
WHATSAPP_MAX = 4096
FEISHU_MAX = 4000
ZALO_MAX = 2000


# ── Zalo formatting ───────────────────────────────────────────────────────────

import re as _re

_RE_FENCED = _re.compile(r"(?s)```[a-zA-Z0-9]*\n?(.*?)```")
_RE_INLINE_CODE = _re.compile(r"`([^`]+)`")
_RE_IMAGE = _re.compile(r"!\[[^\]]*\]\([^)]+\)")
_RE_LINK = _re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_RE_BOLD_ITALIC_STAR = _re.compile(r"\*\*\*([^*]+)\*\*\*")
_RE_BOLD_ITALIC_UNDER = _re.compile(r"___([^_]+)___")
_RE_BOLD_STAR = _re.compile(r"\*\*([^*]+)\*\*")
_RE_BOLD_UNDER = _re.compile(r"__([^_]+)__")
_RE_STRIKE = _re.compile(r"~~([^~]+)~~")
_RE_HEADER = _re.compile(r"(?m)^#{1,6}\s*(.*)")
_RE_HR = _re.compile(r"(?m)^[-_*]{3,}\s*$")
_RE_BLOCKQUOTE = _re.compile(r"(?m)^>\s*(.*)")
_RE_BULLET = _re.compile(r"(?m)^(\s*)[-*+]\s+")
_RE_NEWLINES = _re.compile(r"\n{3,}")


def md_to_zalo(text: str) -> str:
    """Strip markdown for Zalo — plain text with bullet points.

    Mirrors Go internal/channels/zalo/format.go StripMarkdown().
    """
    if not text:
        return text
    text = _RE_FENCED.sub(r"\1", text)
    text = _RE_INLINE_CODE.sub(r"\1", text)
    text = _RE_IMAGE.sub("", text)
    text = _RE_LINK.sub(r"\1 (\2)", text)
    text = _RE_BOLD_ITALIC_STAR.sub(r"\1", text)
    text = _RE_BOLD_ITALIC_UNDER.sub(r"\1", text)
    text = _RE_BOLD_STAR.sub(r"\1", text)
    text = _RE_BOLD_UNDER.sub(r"\1", text)
    text = _RE_STRIKE.sub(r"\1", text)
    text = _RE_HEADER.sub(r"\1", text)
    text = _RE_HR.sub("", text)
    text = _RE_BLOCKQUOTE.sub(r"\1", text)
    text = _RE_BULLET.sub(r"\1• ", text)
    text = _RE_NEWLINES.sub("\n\n", text)
    return text.strip()

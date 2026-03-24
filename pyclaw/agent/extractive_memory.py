"""Extractive memory — regex-based key info extraction from conversation history."""
from __future__ import annotations

import re

# Regex patterns for extractive memory
_RE_DECISION = re.compile(
    r"(?i)(?:decided\s+to|let'?s\s+go\s+with|approved|agreed\s+on|chose|we'?ll\s+use)\s+.{5,120}"
)
_RE_PREFERENCE = re.compile(
    r"(?i)(?:I\s+prefer|don'?t\s+do|always\s+|never\s+|I\s+want|please\s+remember)\s+.{5,120}"
)
_RE_TECH_FACT = re.compile(
    r"(?i)(?:the\s+API\s+is|endpoint\s+is|version\s+is|uses?\s+\S+\s+for)\s+.{3,120}"
)
_RE_URL = re.compile(r"https?://[^\s)<>]{8,200}")
_RE_FILE_PATH = re.compile(r"(?:^|\s)([/~][\w./-]{5,120}|[\w-]+/[\w./-]{5,80})")
_RE_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def extractive_memory_fallback(messages: list[dict]) -> str:
    """Extract key information from conversation using regex patterns.

    Used as safety net when LLM memory flush returns NO_REPLY.
    Returns formatted memory text or empty string.
    """
    texts = [
        m.get("content", "")
        for m in messages
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    if not texts:
        return ""

    combined = "\n".join(str(t) if not isinstance(t, str) else t for t in texts)

    sections: list[str] = []

    decisions = _RE_DECISION.findall(combined)
    if decisions:
        sections.append(
            "## Decisions\n" + "\n".join(f"- {d.strip()}" for d in decisions[:5])
        )

    prefs = _RE_PREFERENCE.findall(combined)
    if prefs:
        sections.append(
            "## Preferences\n" + "\n".join(f"- {p.strip()}" for p in prefs[:5])
        )

    facts = _RE_TECH_FACT.findall(combined)
    if facts:
        sections.append(
            "## Technical Facts\n" + "\n".join(f"- {f.strip()}" for f in facts[:5])
        )

    urls = list(set(_RE_URL.findall(combined)))[:10]
    if urls:
        sections.append("## URLs\n" + "\n".join(f"- {u}" for u in urls))

    dates = list(set(_RE_DATE.findall(combined)))[:5]
    if dates:
        sections.append("## Dates\n" + "\n".join(f"- {d}" for d in dates))

    if not sections:
        return ""
    return "# Extractive Memory Fallback\n\n" + "\n\n".join(sections)

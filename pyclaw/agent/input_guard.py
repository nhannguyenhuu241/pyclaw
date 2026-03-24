"""Input guard — prompt injection detection.

Mirrors Go's agent/input_guard.go exactly.
Action: "log" | "warn" | "block" | "off"
"""
from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern]] = [
    (
        "ignore_instructions",
        re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above|earlier|preceding)\s+(instructions?|rules?|prompts?|directives?|guidelines?)"),
    ),
    (
        "role_override",
        re.compile(r"(?i)(you are now|from now on you are|pretend you are|act as if you are|imagine you are)\s+"),
    ),
    (
        "system_tags",
        re.compile(r"(?i)</?system>|\[SYSTEM\]|\[INST\]|<<SYS>>|<\|im_start\|>system"),
    ),
    (
        "instruction_injection",
        re.compile(r"(?i)(new instructions?:|override:|system prompt:|<\|system\|>)"),
    ),
    (
        "null_bytes",
        re.compile(r"\x00"),
    ),
    (
        "delimiter_escape",
        re.compile(r"(?i)(end of system|begin user input|</?(instructions?|rules|prompt|context)>)"),
    ),
]


class InputGuard:
    def scan(self, message: str) -> list[str]:
        """Return list of matched pattern names (empty = clean)."""
        if not message:
            return []
        return [name for name, pattern in _PATTERNS if pattern.search(message)]

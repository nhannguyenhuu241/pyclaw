"""Shell deny policy — configurable deny patterns for exec tool.

Mirrors Go's internal/tools/shell.go + shell_deny_groups.go.
Provides configurable deny pattern groups for different security levels.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ShellPolicy:
    """Configurable shell execution policy."""

    # Core dangerous patterns — always blocked regardless of level
    core_deny: list[str] = field(default_factory=lambda: [
        r"rm\s+.*-rf", r"rm\s+.*-fr",
        r"\bdd\s+if=", r"\bmkfs\b", r"\bshred\b",
        r":\(\)\s*\{",   # fork bomb
        r"\bsudo\b", r"\bsu\s+-\b",
        r"\bdrop\s+table\b",
        r">\s*/dev/",
        r"\bchmod\s+777\b",
    ])

    # Medium security — blocked unless explicitly allowed
    medium_deny: list[str] = field(default_factory=lambda: [
        r"\bcurl\s+.*\|\s*(sh|bash|python|perl)\b",
        r"\bwget\s+.*\|\s*(sh|bash|python|perl)\b",
        r"\bchmod\s+a\+",
        r"\bapt(-get)?\s+install\b",
        r"\byum\s+install\b",
        r"\bpip\s+install\b",
    ])

    # Aggressive — only allow safe read operations
    aggressive_deny: list[str] = field(default_factory=lambda: [
        r"\bkill\b", r"\bpkill\b",
        r"\bcrontab\b",
        r"\bsystemctl\b",
        r"\bservice\b",
        r"\bnpm\s+install\b",
        r"\bnode\b", r"\bpython3?\b", r"\bruby\b", r"\bperl\b",
    ])

    level: str = "medium"  # "minimal" | "medium" | "aggressive"

    def _get_patterns(self) -> list[re.Pattern]:
        patterns = list(self.core_deny)
        if self.level in ("medium", "aggressive"):
            patterns.extend(self.medium_deny)
        if self.level == "aggressive":
            patterns.extend(self.aggressive_deny)
        return [re.compile(p, re.IGNORECASE) for p in patterns]

    def check(self, command: str) -> Optional[str]:
        """Return deny reason if command matches a deny pattern, else None."""
        for pattern in self._get_patterns():
            if pattern.search(command):
                return f"Command blocked by policy (pattern: {pattern.pattern[:50]})"
        return None

    def is_allowed(self, command: str) -> bool:
        return self.check(command) is None


# Default policy instances
MINIMAL_POLICY = ShellPolicy(level="minimal")
MEDIUM_POLICY = ShellPolicy(level="medium")
AGGRESSIVE_POLICY = ShellPolicy(level="aggressive")


def get_policy(level: str = "medium") -> ShellPolicy:
    policies = {
        "minimal": MINIMAL_POLICY,
        "medium": MEDIUM_POLICY,
        "aggressive": AGGRESSIVE_POLICY,
    }
    return policies.get(level, MEDIUM_POLICY)

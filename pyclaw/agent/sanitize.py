"""Output sanitizer — scrubs API keys, tokens, config leaks from LLM output.

Mirrors Go's agent/sanitize.go.
"""
from __future__ import annotations

import re

# Patterns for common secret formats (mirrors Go's sanitize.go)
_SECRET_PATTERNS: list[tuple[str, re.Pattern, str]] = [
    ("anthropic_key",   re.compile(r"sk-ant-[a-zA-Z0-9\-_]{20,}"),    "[REDACTED:anthropic_key]"),
    ("openai_key",      re.compile(r"sk-(?!ant-)[a-zA-Z0-9]{20,}"),   "[REDACTED:openai_key]"),
    ("google_api_key",  re.compile(r"AIza[0-9A-Za-z\-_]{35}"),        "[REDACTED:google_api_key]"),
    ("generic_bearer",  re.compile(r"(?i)bearer\s+[a-zA-Z0-9\-_.]{20,}"), "[REDACTED:bearer_token]"),
    ("db_dsn",          re.compile(r"(?i)postgres(?:ql)?://[^\s\"'<>]+"), "[REDACTED:db_dsn]"),
    ("redis_dsn",       re.compile(r"(?i)redis://[^\s\"'<>]+"),        "[REDACTED:redis_dsn]"),
    ("env_key",         re.compile(r"(?i)(GOCLAW_[A-Z_]+_KEY|GOCLAW_ENCRYPTION_KEY)\s*=\s*\S+"), "[REDACTED:env_secret]"),
    ("private_key",     re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----[^-]+-----END"), "[REDACTED:private_key]"),
    ("aws_key",         re.compile(r"(?i)aws[_\-]?(?:access[_\-]?key[_\-]?id|secret[_\-]?access[_\-]?key)\s*[=:]\s*\S+"), "[REDACTED:aws_credential]"),
    ("github_token",    re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{36}"), "[REDACTED:github_token]"),
]

# Markdown table pattern for Telegram rendering
_MD_TABLE_RE = re.compile(r"\|.+\|[\r\n]+\|[-: |]+\|[\r\n]+((?:\|.+\|[\r\n]*)+)", re.MULTILINE)


def _render_table_ascii(match: re.Match) -> str:
    """Convert markdown table to ASCII art for Telegram <pre> blocks."""
    full_table = match.group(0)
    lines = [l.strip() for l in full_table.strip().splitlines() if l.strip()]
    if len(lines) < 2:
        return full_table
    # Parse cells
    rows = []
    for line in lines:
        if re.match(r"^\|[-: |]+\|$", line):
            continue  # Skip separator row
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cells)
    if not rows:
        return full_table
    # Calculate column widths
    num_cols = max(len(r) for r in rows)
    widths = [0] * num_cols
    for row in rows:
        for i, cell in enumerate(row[:num_cols]):
            widths[i] = max(widths[i], len(cell))
    # Build ASCII table
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    result_lines = [sep]
    for i, row in enumerate(rows):
        cells_padded = [f" {row[j] if j < len(row) else '':<{widths[j]}} " for j in range(num_cols)]
        result_lines.append("|" + "|".join(cells_padded) + "|")
        if i == 0:  # Header separator
            result_lines.append(sep)
    result_lines.append(sep)
    return "<pre>" + "\n".join(result_lines) + "</pre>"


def render_tables_for_telegram(content: str) -> str:
    """Convert markdown tables to ASCII art in <pre> blocks for Telegram."""
    return _MD_TABLE_RE.sub(_render_table_ascii, content)


def strip_internal_media_refs(content: str) -> str:
    """Strip internal file paths from media references."""
    # Replace /path/to/goclaw_gen_*.png → [image]
    content = re.sub(r"MEDIA:/[^\s]+goclaw_(?:gen|tts|media)_[a-f0-9]+\.[a-z]+", "[media]", content)
    # Replace absolute file paths that look internal
    content = re.sub(r"/(?:home|Users|tmp)/[^\s]*goclaw[^\s]*", "[internal_path]", content)
    return content


def sanitize_output(content: str) -> str:
    """Scrub known secret patterns from LLM output."""
    for _, pattern, replacement in _SECRET_PATTERNS:
        content = pattern.sub(replacement, content)
    return content


def sanitize_assistant_content(content: str, channel: str = "") -> str:
    """Clean up assistant content for display / storage.

    - Strip null bytes
    - Normalize trailing whitespace
    - Scrub secrets
    - Strip internal media paths
    - Render tables for Telegram
    """
    content = content.replace("\x00", "")
    content = sanitize_output(content)
    content = strip_internal_media_refs(content)
    if channel == "telegram":
        content = render_tables_for_telegram(content)
    return content.rstrip()

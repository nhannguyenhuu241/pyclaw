"""System prompt section builders — mirrors Go systemprompt_sections.go.

Each function builds one Markdown section that is assembled into the full
system prompt by the caller (typically systemprompt.py or the agent loop).
"""
from __future__ import annotations

from datetime import datetime, timezone


def build_datetime_section(tz: str = "UTC") -> str:
    """Build the current date/time section for system prompt.

    Uses UTC regardless of the tz hint because pyclaw runs server-side;
    the timezone label is included so the LLM can present local times.
    """
    now_utc = datetime.now(timezone.utc)
    formatted = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    if tz and tz != "UTC":
        return f"## Current Date & Time\n\nCurrent time: {formatted} (user timezone: {tz})"
    return f"## Current Date & Time\n\nCurrent time: {formatted}"


def build_workspace_section(workspace: str) -> str:
    """Build workspace path section."""
    if not workspace:
        return ""
    return f"## Workspace\n\nYour working directory is: `{workspace}`"


def build_tool_policy_section(
    allowed_tools: list[str],
    denied_tools: list[str],
) -> str:
    """Build tool restriction section.

    If both lists are empty, returns an empty string (no restrictions).
    """
    parts: list[str] = []
    if allowed_tools:
        tool_list = ", ".join(f"`{t}`" for t in allowed_tools)
        parts.append(f"**Allowed tools:** {tool_list}")
    if denied_tools:
        tool_list = ", ".join(f"`{t}`" for t in denied_tools)
        parts.append(f"**Denied tools (do not use):** {tool_list}")
    if not parts:
        return ""
    return "## Tool Policy\n\n" + "\n\n".join(parts)


def build_memory_section(memories: list[dict]) -> str:
    """Build memory context section from memory search results.

    Each memory dict is expected to have at least a 'content' key.
    Optional 'source' key is appended as a label.
    """
    if not memories:
        return ""
    lines: list[str] = []
    for mem in memories:
        content = mem.get("content", "").strip()
        if not content:
            continue
        source = mem.get("source", "")
        if source:
            lines.append(f"- {content}  *(source: {source})*")
        else:
            lines.append(f"- {content}")
    if not lines:
        return ""
    return "## Relevant Memory\n\n" + "\n".join(lines)


def build_skills_section(skills: list[dict]) -> str:
    """Build available skills section.

    Each skill dict should have 'name' and optionally 'description'.
    """
    if not skills:
        return ""
    lines: list[str] = []
    for skill in skills:
        name = skill.get("name", "").strip()
        if not name:
            continue
        desc = skill.get("description", "").strip()
        if desc:
            lines.append(f"- **{name}**: {desc}")
        else:
            lines.append(f"- **{name}**")
    if not lines:
        return ""
    return "## Available Skills\n\n" + "\n".join(lines)


def build_context_files_section(files: list[dict]) -> str:
    """Build agent context files section (injected knowledge).

    Each file dict should have 'name' and 'content'.
    Optional 'truncated' bool appends a note.
    """
    if not files:
        return ""
    sections: list[str] = []
    for f in files:
        name = f.get("name", "").strip()
        content = f.get("content", "").strip()
        if not content:
            continue
        truncated = bool(f.get("truncated", False))
        note = " (truncated)" if truncated else ""
        sections.append(f"### {name}{note}\n\n{content}")
    if not sections:
        return ""
    return "## Context Files\n\n" + "\n\n---\n\n".join(sections)

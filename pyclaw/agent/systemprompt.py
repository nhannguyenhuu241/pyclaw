"""System prompt builder — mirrors Go's agent/systemprompt.go (minimal port).

Builds a system prompt for an agent with:
- Identity / workspace context
- Tool listing
- Context files (bootstrap)
- Skills summary
- Extra prompt injection
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ContextFile:
    name: str
    content: str
    truncated: bool = False


@dataclass
class SystemPromptConfig:
    agent_id: str = ""
    model: str = ""
    workspace: str = ""
    channel: str = ""
    peer_kind: str = "direct"
    mode: str = "full"  # "full" | "minimal"
    tool_names: list[str] = field(default_factory=list)
    skills_summary: str = ""
    has_memory: bool = False
    context_files: list[ContextFile] = field(default_factory=list)
    extra_prompt: str = ""
    agent_type: str = "open"
    sandbox_enabled: bool = False
    sandbox_container_dir: str = ""
    sandbox_workspace_access: str = "none"
    # Phase 21: DB-loaded context files (agent-level + user-level)
    db_context_files: list[str] = field(default_factory=list)


_CORE_TOOL_SUMMARIES: dict[str, str] = {
    "read_file":     "Read file contents",
    "write_file":    "Create or overwrite files",
    "list_files":    "List directory contents",
    "exec":          "Run shell commands",
    "memory_search": "Search indexed memory files",
    "memory_save":   "Save a fact to memory",
    "web_fetch":     "Fetch content from a public URL",
    "spawn":         "Spawn a subagent to handle a task",
    "mcp":           "Call an MCP server tool",
}


def build_system_prompt(cfg: SystemPromptConfig) -> str:
    parts: list[str] = []

    # ── Identity / workspace ─────────────────────────────────────────────
    if cfg.workspace:
        parts.append(f"## Workspace\n\nYour working directory is: `{cfg.workspace}`")

    # ── Tooling section ──────────────────────────────────────────────────
    if cfg.tool_names and cfg.mode == "full":
        tool_lines = []
        for name in cfg.tool_names:
            desc = _CORE_TOOL_SUMMARIES.get(name, "")
            if desc:
                tool_lines.append(f"- **{name}**: {desc}")
            else:
                tool_lines.append(f"- **{name}**")
        if tool_lines:
            parts.append("## Tooling\n\n" + "\n".join(tool_lines))

    # ── Sandbox info ─────────────────────────────────────────────────────
    if cfg.sandbox_enabled and cfg.mode == "full":
        sandbox_info = f"Shell commands execute inside a Docker sandbox.\nContainer workdir: `{cfg.sandbox_container_dir or '/workspace'}`"
        if cfg.sandbox_workspace_access == "ro":
            sandbox_info += "\nWorkspace is mounted read-only."
        elif cfg.sandbox_workspace_access == "rw":
            sandbox_info += "\nWorkspace is mounted read-write."
        parts.append(f"## Sandbox\n\n{sandbox_info}")

    # ── Skills ───────────────────────────────────────────────────────────
    if cfg.skills_summary and cfg.mode == "full":
        parts.append(f"## Skills\n\n{cfg.skills_summary}")

    # ── Context files (bootstrap) ────────────────────────────────────────
    if cfg.context_files:
        ctx_parts = []
        for cf in cfg.context_files:
            truncation_note = " (truncated)" if cf.truncated else ""
            ctx_parts.append(f"### {cf.name}{truncation_note}\n\n{cf.content}")
        parts.append("## Project Context\n\n" + "\n\n---\n\n".join(ctx_parts))

    # ── DB-loaded context files (agent-level + user-level) ────────────────
    if cfg.db_context_files and cfg.mode == "full":
        for fc in cfg.db_context_files:
            if fc.strip():
                parts.append(fc.strip())

    # ── Extra prompt ─────────────────────────────────────────────────────
    if cfg.extra_prompt:
        parts.append(cfg.extra_prompt)

    return "\n\n".join(p for p in parts if p.strip())

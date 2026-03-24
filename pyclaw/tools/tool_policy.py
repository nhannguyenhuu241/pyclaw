"""Tool access policy — control which tools agents can use.

Mirrors Go's internal/tools/policy.go.

Policy layers (from Go):
1. Global tool allow/deny list (config)
2. Per-agent tool allow/deny list
3. Per-channel/group policy
4. Owner-only tools check
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ToolPolicy:
    """Resolved tool access policy for an agent session."""
    allow: list[str] = field(default_factory=list)    # empty = all allowed
    deny: list[str] = field(default_factory=list)
    profile: str = ""  # "readonly" | "safe" | "full" | ""

    def is_allowed(self, tool_name: str) -> bool:
        """Check if a tool is allowed by this policy."""
        # Deny list takes precedence
        if tool_name in self.deny:
            return False
        # Allow list: if set, only listed tools are allowed
        if self.allow and tool_name not in self.allow:
            return False
        # Profile-based restrictions
        if self.profile == "readonly":
            return tool_name in _READONLY_TOOLS
        if self.profile == "safe":
            return tool_name not in _UNSAFE_TOOLS
        return True  # "full" or no profile = all allowed

    def filter_tools(self, tool_names: list[str]) -> list[str]:
        """Return tools that pass this policy."""
        return [t for t in tool_names if self.is_allowed(t)]


# Tools allowed in readonly mode
_READONLY_TOOLS = frozenset({
    "read_file", "list_files", "web_fetch", "web_search",
    "memory_search", "sessions_list", "sessions_status",
    "skill_search", "datetime", "list_credentials",
    "read_image", "read_document", "read_audio", "read_video",
    "knowledge_graph",
})

# Tools blocked in "safe" mode
_UNSAFE_TOOLS = frozenset({
    "exec", "exec_with_approval", "credentialed_exec",
    "browser", "delegate", "spawn",
    "create_image", "create_audio", "create_video",
    "write_file", "edit_file",
})


def build_policy(
    global_allow: list[str] | None = None,
    global_deny: list[str] | None = None,
    agent_allow: list[str] | None = None,
    agent_deny: list[str] | None = None,
    profile: str = "",
) -> ToolPolicy:
    """Merge global and agent-level policies."""
    # Merge deny lists (both apply)
    deny = list(set((global_deny or []) + (agent_deny or [])))
    # Agent allow list overrides global if set
    allow = agent_allow if agent_allow else (global_allow or [])
    return ToolPolicy(allow=allow, deny=deny, profile=profile)


# Default safe policy (no destructive ops)
SAFE_POLICY = ToolPolicy(profile="safe")
# Readonly policy
READONLY_POLICY = ToolPolicy(profile="readonly")
# Full access policy
FULL_POLICY = ToolPolicy()

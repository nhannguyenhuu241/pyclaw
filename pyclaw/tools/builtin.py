"""Built-in tools: filesystem, exec, web_fetch, memory.

Security:
- filesystem: workspace-restricted (path traversal prevention)
- exec: shell deny patterns + timeout (mirrors Go tools/shell.go)
- web_fetch: SSRF protection (blocks private/loopback IPs)
- memory: save/search via MemoryStore
"""
from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from pyclaw.tools.registry import Tool, ToolResult

# ── Shell deny patterns (mirrors Go tools/shell_deny_groups.go) ───────────────
_DENY_PATTERNS = [
    re.compile(p, re.IGNORECASE) for p in [
        r"rm\s+.*-rf", r"rm\s+.*-fr",                # rm -rf variants
        r"rm\$\{?IFS", r"r\\\Sm",                     # IFS bypass: rm${IFS}-rf
        r"\bdd\s+if=", r"\bmkfs\b", r"\bshred\b",    # disk destruction
        r":\(\)\s*\{",                                  # fork bomb
        r"\bchmod\s+777\b", r"\bchmod\s+a\+",        # world-writable
        r"\bcurl\s+.*\|\s*(sh|bash|python|perl)\b",  # curl pipe exec
        r"\bwget\s+.*\|\s*(sh|bash|python|perl)\b",
        r"\bsudo\b", r"\bsu\s+-\b",                   # privilege escalation
        r"\bdrop\s+table\b",                           # SQL injection via shell
        r"[`$]\([^)]*rm\s",                            # command substitution rm
    ]
]

# ── SSRF protection: blocked IP ranges ────────────────────────────────────────
_PRIVATE_RANGES = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),   # link-local
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
]


def _is_private_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if not host:
        return True
    # Block localhost names
    if host in ("localhost", "local"):
        return True
    try:
        addr = ipaddress.ip_address(host)
        return any(addr in net for net in _PRIVATE_RANGES)
    except ValueError:
        # DNS lookup
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = ipaddress.ip_address(info[4][0])
                if any(addr in net for net in _PRIVATE_RANGES):
                    return True
        except Exception:
            pass
    return False


def _resolve_path(workspace: str, rel_path: str) -> tuple[Path, str | None]:
    """Resolve path relative to workspace; return (abs_path, error_or_None)."""
    workspace_path = Path(workspace).expanduser().resolve()
    try:
        abs_path = (workspace_path / rel_path).resolve()
    except Exception as exc:
        return workspace_path, str(exc)
    # Prevent path traversal
    try:
        abs_path.relative_to(workspace_path)
    except ValueError:
        return abs_path, f"path '{rel_path}' is outside workspace"
    return abs_path, None


# ── read_file ─────────────────────────────────────────────────────────────────

class ReadFileTool:
    def __init__(self, workspace: str, restrict: bool = True):
        self._workspace = workspace
        self._restrict = restrict

    def tool_name(self) -> str:
        return "read_file"

    def tool_description(self) -> str:
        return "Read the contents of a file in the workspace."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to workspace"},
            },
            "required": ["path"],
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        rel = arguments.get("path", "")
        if not rel:
            return ToolResult.error("path is required")
        abs_path, err = _resolve_path(self._workspace, rel)
        if err:
            return ToolResult.error(err)
        if not abs_path.exists():
            return ToolResult.error(f"file not found: {rel}")
        if not abs_path.is_file():
            return ToolResult.error(f"not a file: {rel}")
        try:
            content = abs_path.read_text(encoding="utf-8", errors="replace")
            return ToolResult.ok(content)
        except Exception as exc:
            return ToolResult.error(str(exc))


# ── write_file ────────────────────────────────────────────────────────────────

class WriteFileTool:
    def __init__(self, workspace: str, restrict: bool = True):
        self._workspace = workspace
        self._restrict = restrict

    def tool_name(self) -> str:
        return "write_file"

    def tool_description(self) -> str:
        return "Write content to a file in the workspace. Creates parent directories if needed."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to workspace"},
                "content": {"type": "string", "description": "File content to write"},
            },
            "required": ["path", "content"],
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        rel = arguments.get("path", "")
        content = arguments.get("content", "")
        if not rel:
            return ToolResult.error("path is required")
        abs_path, err = _resolve_path(self._workspace, rel)
        if err:
            return ToolResult.error(err)
        try:
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_text(content, encoding="utf-8")
            return ToolResult.ok(f"Written {len(content)} bytes to {rel}")
        except Exception as exc:
            return ToolResult.error(str(exc))


# ── list_files ────────────────────────────────────────────────────────────────

class ListFilesTool:
    def __init__(self, workspace: str, restrict: bool = True):
        self._workspace = workspace
        self._restrict = restrict

    def tool_name(self) -> str:
        return "list_files"

    def tool_description(self) -> str:
        return "List files and directories in a workspace directory."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path (default: workspace root)", "default": "."},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        rel = arguments.get("path", ".")
        abs_path, err = _resolve_path(self._workspace, rel)
        if err:
            return ToolResult.error(err)
        if not abs_path.exists():
            return ToolResult.error(f"directory not found: {rel}")
        if not abs_path.is_dir():
            return ToolResult.error(f"not a directory: {rel}")
        try:
            entries = sorted(abs_path.iterdir(), key=lambda p: (p.is_file(), p.name))
            lines = []
            for e in entries[:200]:  # cap at 200 entries
                kind = "FILE" if e.is_file() else "DIR "
                lines.append(f"{kind} {e.name}")
            return ToolResult.ok("\n".join(lines) or "(empty)")
        except Exception as exc:
            return ToolResult.error(str(exc))


# ── exec ──────────────────────────────────────────────────────────────────────

class ExecTool:
    def __init__(
        self,
        workspace: str,
        timeout: int = 30,
        restrict: bool = True,
    ):
        self._workspace = workspace
        self._timeout = timeout
        self._restrict = restrict

    def tool_name(self) -> str:
        return "exec"

    def tool_description(self) -> str:
        return "Execute a shell command in the workspace directory."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (max 120)", "default": 30},
            },
            "required": ["command"],
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        cmd = arguments.get("command", "")
        if not cmd:
            return ToolResult.error("command is required")

        # Check deny patterns
        for pattern in _DENY_PATTERNS:
            if pattern.search(cmd):
                return ToolResult.error(f"command denied: matches security pattern '{pattern.pattern}'")

        timeout = min(int(arguments.get("timeout", self._timeout)), 120)
        workspace = Path(self._workspace).expanduser().resolve()
        workspace.mkdir(parents=True, exist_ok=True)

        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(workspace),
            )
            try:
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill()
                return ToolResult.error(f"command timed out after {timeout}s")

            output = stdout.decode("utf-8", errors="replace") if stdout else ""
            # Cap output at 1MB
            if len(output) > 1_000_000:
                output = output[:1_000_000] + "\n[output truncated]"

            if proc.returncode != 0:
                return ToolResult(content=output or f"exit code {proc.returncode}", is_error=True)
            return ToolResult.ok(output or "(no output)")
        except Exception as exc:
            return ToolResult.error(str(exc))


# ── web_fetch ─────────────────────────────────────────────────────────────────

class WebFetchTool:
    def __init__(self, max_bytes: int = 1_000_000):
        self._max_bytes = max_bytes

    def tool_name(self) -> str:
        return "web_fetch"

    def tool_description(self) -> str:
        return "Fetch the content of a public URL. Returns the response body as text."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to fetch (must be public)"},
            },
            "required": ["url"],
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        import httpx
        url = arguments.get("url", "")
        if not url:
            return ToolResult.error("url is required")

        # SSRF protection
        if _is_private_url(url):
            return ToolResult.error("security.ssrf: URL resolves to a private/internal address")

        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=False,  # prevent SSRF via redirect
            ) as client:
                resp = await client.get(url, headers={"User-Agent": "pyclaw/0.1"})
                # Handle redirects manually to check SSRF on each hop
                if resp.is_redirect:
                    location = resp.headers.get("location", "")
                    if _is_private_url(location):
                        return ToolResult.error("security.ssrf: redirect target is a private address")
                    resp = await client.get(location, headers={"User-Agent": "pyclaw/0.1"})
                resp.raise_for_status()
                content = resp.text[:self._max_bytes]
                if len(resp.content) > self._max_bytes:
                    content += "\n[response truncated]"
                return ToolResult.ok(content)
        except Exception as exc:
            return ToolResult.error(str(exc))


# ── memory tools ──────────────────────────────────────────────────────────────

class MemorySearchTool:
    def __init__(self, memory_store, agent_id, user_id: Optional[str] = None):
        self._store = memory_store
        self._agent_id = agent_id
        self._user_id = user_id

    def tool_name(self) -> str:
        return "memory_search"

    def tool_description(self) -> str:
        return "Search indexed memory files (MEMORY.md + memory/*.md) using full-text search."

    def tool_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "description": "Max results (default 6)", "default": 6},
            },
            "required": ["query"],
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        query = arguments.get("query", "")
        limit = int(arguments.get("limit", 6))
        if not query:
            return ToolResult.error("query is required")
        try:
            chunks = await self._store.search_text(
                agent_id=self._agent_id,
                user_id=self._user_id,
                query=query,
                limit=limit,
            )
            if not chunks:
                return ToolResult.ok("No results found.")
            parts = []
            for chunk in chunks:
                parts.append(f"[{chunk.path}:{chunk.start_line}-{chunk.end_line}]\n{chunk.text}")
            return ToolResult.ok("\n\n---\n\n".join(parts))
        except Exception as exc:
            return ToolResult.error(str(exc))


def build_default_registry(
    workspace: str,
    restrict_to_workspace: bool = True,
    memory_store=None,
    agent_id=None,
    user_id: Optional[str] = None,
    pool=None,
    encryption_key: str = "",
    tts_manager=None,
    channel_manager=None,
) -> "ToolRegistry":
    """Build a ToolRegistry with the standard set of built-in tools."""
    from pyclaw.tools.registry import ToolRegistry
    from pyclaw.tools.edit_tool import EditFileTool
    from pyclaw.tools.datetime_tool import DatetimeTool
    from pyclaw.tools.message_tool import MessageTool
    from pyclaw.tools.web_search import WebSearchTool
    from pyclaw.tools.knowledge_graph_tool import KnowledgeGraphTool
    from pyclaw.tools.skill_tool import SkillSearchTool
    from pyclaw.tools.subagent_tool import SubagentTool
    # Phase 13: media tools
    from pyclaw.tools.media_read import ReadImageTool, ReadAudioTool, ReadVideoTool, ReadDocumentTool
    from pyclaw.tools.media_gen import CreateImageTool, CreateAudioTool, CreateVideoTool
    from pyclaw.tools.tts_tool import TtsTool
    # Phase 14: agent/session tools
    from pyclaw.tools.sessions_tool import SessionsListTool, SessionStatusTool, SessionsHistoryTool, SessionsSendTool
    from pyclaw.tools.announce_tool import AnnounceTool
    from pyclaw.tools.group_members_tool import ListGroupMembersTool

    reg = ToolRegistry()
    # Core filesystem
    reg.register(ReadFileTool(workspace, restrict_to_workspace))
    reg.register(WriteFileTool(workspace, restrict_to_workspace))
    reg.register(ListFilesTool(workspace, restrict_to_workspace))
    reg.register(EditFileTool(workspace, restrict_to_workspace))
    # Exec
    reg.register(ExecTool(workspace))
    # Web
    reg.register(WebFetchTool())
    reg.register(WebSearchTool())
    # Utility
    reg.register(DatetimeTool())
    reg.register(MessageTool())
    # Media read tools (use provider chain — graceful if no provider)
    reg.register(ReadImageTool(pool, encryption_key, workspace))
    reg.register(ReadAudioTool(pool, encryption_key, workspace))
    reg.register(ReadVideoTool(pool, encryption_key, workspace))
    reg.register(ReadDocumentTool(pool, encryption_key, workspace))
    # Media gen tools (graceful stub if no provider)
    reg.register(CreateImageTool(pool, encryption_key, workspace))
    reg.register(CreateAudioTool(pool, encryption_key, workspace))
    reg.register(CreateVideoTool(pool, encryption_key, workspace))
    # TTS
    reg.register(TtsTool(tts_manager, workspace))
    # Memory
    if memory_store and agent_id:
        reg.register(MemorySearchTool(memory_store, agent_id, user_id))
    # Knowledge + skills + delegation + session + cron tools (require pool)
    if pool:
        reg.register(KnowledgeGraphTool(pool))
        reg.register(SkillSearchTool(pool))
        reg.register(SubagentTool(pool, encryption_key))
        reg.register(SessionsListTool(pool))
        reg.register(SessionStatusTool(pool))
        reg.register(SessionsHistoryTool(pool))
        reg.register(SessionsSendTool(pool))
        from pyclaw.tools.team_tasks_tool import TeamTasksTool
        reg.register(TeamTasksTool(pool))
        from pyclaw.tools.cron_tool import CronTool
        reg.register(CronTool(pool))
    # Channel-dependent tools
    if channel_manager:
        reg.register(AnnounceTool(channel_manager))
        reg.register(ListGroupMembersTool(channel_manager))

    # Phase 19: credential + browser + expanded skill tools
    from pyclaw.tools.credential_tool import CredentialContextTool, ListCredentialsTool
    reg.register(CredentialContextTool(pool, encryption_key))
    reg.register(ListCredentialsTool())

    if pool:
        from pyclaw.tools.skill_tool import UseSkillTool, ManageSkillTool
        reg.register(UseSkillTool(pool))
        reg.register(ManageSkillTool(pool))

    # Browser tool — lazy import (playwright is an optional dependency)
    try:
        from pyclaw.tools.browser_tool import BrowserTool  # type: ignore
        reg.register(BrowserTool())
    except ImportError:
        pass  # playwright not installed — browser tool unavailable

    # Phase 26: enhanced web_fetch + exec_approval
    from pyclaw.tools.web_fetch_enhanced import WebFetchEnhancedTool
    # Replace the basic WebFetchTool with enhanced version
    reg._tools["web_fetch"] = WebFetchEnhancedTool()

    from pyclaw.tools.exec_approval import ExecApprovalTool
    reg.register(ExecApprovalTool())

    # Phase 32: spawn tool (root depth=0)
    from pyclaw.tools.spawn_tool import SpawnTool
    if pool:
        reg.register(SpawnTool(pool, encryption_key, depth=0))

    # Phase 35: publish skill
    if pool:
        from pyclaw.tools.publish_skill_tool import PublishSkillTool
        reg.register(PublishSkillTool(pool))

    return reg

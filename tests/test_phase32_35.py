"""Tests for Phases 32-35: spawn tool, teams workspace WS, Telegram stream, tool policy."""
from __future__ import annotations

import asyncio
import pytest


# ── Phase 32: Spawn tool ─────────────────────────────────────────────────────

from pyclaw.tools.spawn_tool import SpawnTool, MAX_SUBAGENT_DEPTH, _active_subagents


class TestSpawnTool:
    def test_tool_name(self):
        assert SpawnTool().tool_name() == "spawn"

    def test_schema(self):
        schema = SpawnTool().tool_schema()
        assert "agent" in schema["properties"]
        assert "task" in schema["properties"]
        assert "mode" in schema["properties"]
        modes = schema["properties"]["mode"]["enum"]
        assert "sync" in modes
        assert "async" in modes

    @pytest.mark.asyncio
    async def test_missing_agent(self):
        result = await SpawnTool().execute({"task": "do something"}, {})
        assert result.is_error
        assert "agent" in result.content.lower()

    @pytest.mark.asyncio
    async def test_missing_task(self):
        result = await SpawnTool().execute({"agent": "default"}, {})
        assert result.is_error

    @pytest.mark.asyncio
    async def test_depth_limit(self):
        """Spawning at max depth should fail."""
        tool = SpawnTool(depth=MAX_SUBAGENT_DEPTH)
        result = await tool.execute({"agent": "default", "task": "test"}, {})
        assert result.is_error
        assert "depth" in result.content.lower()

    def test_registered_in_registry(self):
        """spawn tool should be in build_default_registry when pool available."""
        from pyclaw.tools.builtin import build_default_registry
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            reg = build_default_registry(workspace=tmp, pool=None)
            # Without pool, spawn tool not registered
            assert reg.get("spawn") is None


# ── Phase 33: Teams workspace WS ─────────────────────────────────────────────

from pyclaw.ws.methods.teams_workspace import make_teams_workspace_methods


class TestTeamsWorkspaceMethods:
    def test_methods_defined(self):
        methods = make_teams_workspace_methods()
        assert "teams.workspace.list" in methods
        assert "teams.workspace.get" in methods
        assert "teams.workspace.upload" in methods

    def test_all_callable(self):
        methods = make_teams_workspace_methods()
        for handler in methods.values():
            assert callable(handler)


# ── Phase 34: Telegram streaming ─────────────────────────────────────────────

class TestTelegramStream:
    def test_importable(self):
        from pyclaw.channels.telegram_stream import TelegramStream
        assert TelegramStream is not None

    def test_stream_properties(self):
        from pyclaw.channels.telegram_stream import TelegramStream, _EDIT_DEBOUNCE
        assert _EDIT_DEBOUNCE > 0

    def test_telegram_commands_importable(self):
        from pyclaw.channels.telegram_commands import (
            TelegramCommandRouter, get_router, _BUILTIN_COMMANDS
        )
        assert "start" in _BUILTIN_COMMANDS
        assert "help" in _BUILTIN_COMMANDS

    def test_command_router_register(self):
        from pyclaw.channels.telegram_commands import TelegramCommandRouter
        router = TelegramCommandRouter()
        called = []
        async def handler(msg, channel):
            called.append(True)
        router.register("mycommand", handler)
        assert "mycommand" in router._handlers

    @pytest.mark.asyncio
    async def test_builtin_start_command(self):
        from pyclaw.channels.telegram_commands import TelegramCommandRouter
        from pyclaw.channels.protocol import InboundMessage
        router = TelegramCommandRouter()
        msg = InboundMessage(channel="test", chat_id="1", user_id="u1", username="user", text="/start")
        reply = await router.dispatch("/start", msg, None)
        assert reply is not None
        assert "Hello" in reply or "hello" in reply.lower()

    @pytest.mark.asyncio
    async def test_builtin_help_command(self):
        from pyclaw.channels.telegram_commands import TelegramCommandRouter
        from pyclaw.channels.protocol import InboundMessage
        router = TelegramCommandRouter()
        msg = InboundMessage(channel="test", chat_id="1", user_id="u1", username="user", text="/help")
        reply = await router.dispatch("/help", msg, None)
        assert reply is not None
        assert "/" in reply  # Contains command list

    @pytest.mark.asyncio
    async def test_unknown_command_forwards(self):
        from pyclaw.channels.telegram_commands import TelegramCommandRouter
        from pyclaw.channels.protocol import InboundMessage
        router = TelegramCommandRouter()
        msg = InboundMessage(channel="test", chat_id="1", user_id="u1", username="user", text="/unknowncmd")
        reply = await router.dispatch("/unknowncmd", msg, None)
        assert reply is None  # Should forward as regular message

    @pytest.mark.asyncio
    async def test_non_command_returns_none(self):
        from pyclaw.channels.telegram_commands import TelegramCommandRouter
        from pyclaw.channels.protocol import InboundMessage
        router = TelegramCommandRouter()
        msg = InboundMessage(channel="test", chat_id="1", user_id="u1", username="user", text="hello world")
        reply = await router.dispatch("hello world", msg, None)
        assert reply is None


# ── Phase 35: Tool policy ─────────────────────────────────────────────────────

from pyclaw.tools.tool_policy import (
    ToolPolicy, build_policy, SAFE_POLICY, READONLY_POLICY, FULL_POLICY,
    _READONLY_TOOLS, _UNSAFE_TOOLS,
)


class TestToolPolicy:
    def test_full_policy_allows_all(self):
        assert FULL_POLICY.is_allowed("exec")
        assert FULL_POLICY.is_allowed("read_file")
        assert FULL_POLICY.is_allowed("create_image")
        assert FULL_POLICY.is_allowed("spawn")

    def test_readonly_policy(self):
        assert READONLY_POLICY.is_allowed("read_file")
        assert READONLY_POLICY.is_allowed("web_fetch")
        assert READONLY_POLICY.is_allowed("memory_search")
        assert not READONLY_POLICY.is_allowed("exec")
        assert not READONLY_POLICY.is_allowed("write_file")
        assert not READONLY_POLICY.is_allowed("create_image")

    def test_safe_policy(self):
        assert SAFE_POLICY.is_allowed("read_file")
        assert SAFE_POLICY.is_allowed("web_fetch")
        assert SAFE_POLICY.is_allowed("memory_search")
        assert not SAFE_POLICY.is_allowed("exec")
        assert not SAFE_POLICY.is_allowed("browser")
        assert not SAFE_POLICY.is_allowed("spawn")

    def test_deny_list(self):
        policy = ToolPolicy(deny=["exec", "browser"])
        assert not policy.is_allowed("exec")
        assert not policy.is_allowed("browser")
        assert policy.is_allowed("read_file")
        assert policy.is_allowed("web_fetch")

    def test_allow_list(self):
        policy = ToolPolicy(allow=["read_file", "web_fetch"])
        assert policy.is_allowed("read_file")
        assert policy.is_allowed("web_fetch")
        assert not policy.is_allowed("exec")
        assert not policy.is_allowed("create_image")

    def test_deny_overrides_allow(self):
        policy = ToolPolicy(allow=["exec", "read_file"], deny=["exec"])
        assert not policy.is_allowed("exec")
        assert policy.is_allowed("read_file")

    def test_filter_tools(self):
        policy = ToolPolicy(allow=["read_file", "write_file", "web_fetch"])
        tools = ["read_file", "exec", "write_file", "create_image", "web_fetch"]
        filtered = policy.filter_tools(tools)
        assert set(filtered) == {"read_file", "write_file", "web_fetch"}

    def test_build_policy_merge(self):
        policy = build_policy(
            global_deny=["exec"],
            agent_allow=["read_file", "web_fetch", "exec"],
            agent_deny=["web_fetch"],
        )
        # exec denied by global; web_fetch denied by agent
        assert not policy.is_allowed("exec")
        assert not policy.is_allowed("web_fetch")
        assert policy.is_allowed("read_file")

    def test_readonly_tools_defined(self):
        assert "read_file" in _READONLY_TOOLS
        assert "web_fetch" in _READONLY_TOOLS
        assert "memory_search" in _READONLY_TOOLS

    def test_unsafe_tools_defined(self):
        assert "exec" in _UNSAFE_TOOLS
        assert "browser" in _UNSAFE_TOOLS
        assert "spawn" in _UNSAFE_TOOLS


# ── Phase 35: Publish skill tool ──────────────────────────────────────────────

class TestPublishSkillTool:
    def test_importable(self):
        from pyclaw.tools.publish_skill_tool import PublishSkillTool
        tool = PublishSkillTool()
        assert tool.tool_name() == "publish_skill"

    def test_schema(self):
        from pyclaw.tools.publish_skill_tool import PublishSkillTool
        schema = PublishSkillTool().tool_schema()
        assert "slug" in schema["properties"]
        assert "visibility" in schema["properties"]

    @pytest.mark.asyncio
    async def test_no_slug(self):
        from pyclaw.tools.publish_skill_tool import PublishSkillTool
        result = await PublishSkillTool().execute({}, {})
        assert result.is_error
        assert "slug" in result.content.lower()

    @pytest.mark.asyncio
    async def test_no_pool(self):
        from pyclaw.tools.publish_skill_tool import PublishSkillTool
        result = await PublishSkillTool(pool=None).execute({"slug": "my-skill"}, {})
        assert result.is_error
        assert "database" in result.content.lower()

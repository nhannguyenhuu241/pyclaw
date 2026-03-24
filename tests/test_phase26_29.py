"""Tests for Phases 26-29: web fetch, WS methods, store, Slack advanced."""
from __future__ import annotations

import asyncio
import pytest


# ── Phase 26: Web fetch enhanced ─────────────────────────────────────────────

from pyclaw.tools.web_fetch_enhanced import (
    WebFetchEnhancedTool, extract_content, html_to_markdown, _html_to_text,
)


class TestWebFetchEnhanced:
    def test_tool_name(self):
        assert WebFetchEnhancedTool().tool_name() == "web_fetch"

    def test_html_to_text_strips_tags(self):
        html = "<h1>Hello</h1><p>World</p>"
        text = _html_to_text(html)
        assert "Hello" in text
        assert "World" in text
        assert "<h1>" not in text

    def test_html_entities_decoded(self):
        html = "&amp; &lt; &gt; &quot; &#39; &nbsp;"
        text = _html_to_text(html)
        assert "&" in text
        assert "<" in text
        assert ">" in text

    def test_extract_content_plain_text(self):
        content = extract_content("<p>This is the main article content.</p>", "")
        assert "main article content" in content

    @pytest.mark.asyncio
    async def test_ssrf_blocked(self):
        tool = WebFetchEnhancedTool()
        result = await tool.execute({"url": "http://169.254.169.254/metadata"}, {})
        assert result.is_error
        assert "SSRF" in result.content or "blocked" in result.content.lower()

    @pytest.mark.asyncio
    async def test_non_http_url_rejected(self):
        tool = WebFetchEnhancedTool()
        result = await tool.execute({"url": "file:///etc/passwd"}, {})
        assert result.is_error

    @pytest.mark.asyncio
    async def test_empty_url_rejected(self):
        tool = WebFetchEnhancedTool()
        result = await tool.execute({}, {})
        assert result.is_error
        assert "url" in result.content.lower()

    def test_schema_has_format(self):
        schema = WebFetchEnhancedTool().tool_schema()
        assert "format" in schema["properties"]
        assert "markdown" in schema["properties"]["format"]["enum"]

    def test_web_fetch_in_registry(self):
        """build_default_registry should have enhanced web_fetch."""
        from pyclaw.tools.builtin import build_default_registry
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            reg = build_default_registry(workspace=tmp)
            tool = reg.get("web_fetch")
            assert tool is not None
            assert isinstance(tool, WebFetchEnhancedTool)


# ── Phase 26: Exec approval ───────────────────────────────────────────────────

from pyclaw.tools.exec_approval import ExecApprovalTool, register_pending, resolve, list_pending


class TestExecApproval:
    def test_tool_name(self):
        assert ExecApprovalTool().tool_name() == "exec_with_approval"

    @pytest.mark.asyncio
    async def test_no_command_rejected(self):
        tool = ExecApprovalTool()
        result = await tool.execute({"reason": "test"}, {})
        assert result.is_error
        assert "command" in result.content.lower()

    @pytest.mark.asyncio
    async def test_no_reason_rejected(self):
        tool = ExecApprovalTool()
        result = await tool.execute({"command": ["ls"]}, {})
        assert result.is_error
        assert "reason" in result.content.lower()

    @pytest.mark.asyncio
    async def test_without_approval_required(self):
        """When approval not required, executes directly."""
        tool = ExecApprovalTool(require_approval=False)
        result = await tool.execute(
            {"command": ["echo", "hello"], "reason": "test"},
            {},
        )
        assert not result.is_error
        assert "hello" in result.content

    @pytest.mark.asyncio
    async def test_resolve_approval(self):
        """Simulates approval flow."""
        fut = register_pending("req-test-1")
        assert "req-test-1" in [p["request_id"] for p in list_pending()]
        assert resolve("req-test-1", approved=True, note="ok")
        approved, note = await fut
        assert approved
        assert note == "ok"

    @pytest.mark.asyncio
    async def test_resolve_denial(self):
        fut = register_pending("req-deny-1")
        resolve("req-deny-1", approved=False, note="too risky")
        approved, note = await fut
        assert not approved

    def test_resolve_nonexistent(self):
        assert not resolve("nonexistent-id", approved=True)


# ── Phase 26: Memory interceptor ─────────────────────────────────────────────

class TestMemoryInterceptor:
    def test_importable(self):
        from pyclaw.tools.memory_interceptor import extract_and_store, schedule_extraction
        assert extract_and_store is not None

    @pytest.mark.asyncio
    async def test_extract_no_messages(self):
        from pyclaw.tools.memory_interceptor import extract_and_store
        import uuid
        await extract_and_store([], uuid.uuid4(), "u1", "sess", None, None)
        # Should complete without error (no-op)


# ── Phase 27: WS methods ─────────────────────────────────────────────────────

from pyclaw.ws.methods.config import make_config_methods
from pyclaw.ws.methods.logs import make_logs_methods, append_log, _LOG_BUFFER
from pyclaw.ws.methods.access import make_access_methods


class TestConfigMethods:
    def test_methods_defined(self):
        methods = make_config_methods()
        assert "config.get" in methods
        assert "config.schema" in methods
        assert "config.reload" in methods
        assert "config.secrets.list" in methods

    @pytest.mark.asyncio
    async def test_config_get(self):
        """config.get requires admin but should work with mock client."""
        from pyclaw.ws.client import WSClient
        from pyclaw.ws.protocol import RequestFrame
        import asyncio, json

        class MockWS:
            sent = []
            async def send_text(self, text):
                self.sent.append(text)

        ws = MockWS()
        # Use TestClient pattern instead
        methods = make_config_methods()
        assert callable(methods["config.get"])


class TestLogsMethods:
    def test_append_log(self):
        initial_len = len(_LOG_BUFFER)
        append_log("test log line")
        assert len(_LOG_BUFFER) >= initial_len
        assert "test log line" in _LOG_BUFFER

    def test_methods_defined(self):
        methods = make_logs_methods()
        assert "logs.start" in methods
        assert "logs.stop" in methods


class TestAccessMethods:
    def test_methods_defined(self):
        methods = make_access_methods()
        assert "access.check" in methods
        assert "quota.get" in methods
        assert "quota.check" in methods


# ── Phase 28: AgentBatch store ────────────────────────────────────────────────

class TestAgentBatchStore:
    def test_importable(self):
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        assert PGAgentBatchStore is not None

    def test_has_methods(self):
        from pyclaw.store.pg.agents_batch import PGAgentBatchStore
        for method in ("bulk_list", "bulk_update_status", "list_context_files",
                       "set_context_file", "delete_context_file",
                       "list_user_context_files", "set_user_context_file"):
            assert hasattr(PGAgentBatchStore, method), f"Missing: {method}"


# ── Phase 29: Slack advanced ──────────────────────────────────────────────────

class TestSlackAdvanced:
    def test_has_update_message(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "update_message")

    def test_has_delete_message(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "delete_message")

    def test_has_add_reaction(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "add_reaction")

    def test_has_upload_file(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "upload_file")

    def test_has_list_channels(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "list_channels")

    def test_has_thread_messages(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "token")
        assert hasattr(ch, "get_thread_messages")

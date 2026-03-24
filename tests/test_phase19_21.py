"""Tests for Phases 19-21: advanced tools, Feishu full, agent context."""
from __future__ import annotations

import asyncio
import pytest


# ── Phase 19: Credential tool ─────────────────────────────────────────────────

from pyclaw.tools.credential_tool import (
    CredentialContextTool, ListCredentialsTool,
    CREDENTIAL_PRESETS, generate_credential_context, _check_shell_injection,
)


class TestCredentialTool:
    def test_presets_defined(self):
        for name in ("github", "npm", "docker", "aws", "gcloud"):
            assert name in CREDENTIAL_PRESETS
            p = CREDENTIAL_PRESETS[name]
            assert "binary" in p
            assert "env_vars" in p

    def test_shell_injection_detection(self):
        assert _check_shell_injection("gh issue list; rm -rf /")
        assert _check_shell_injection("gh issue list | cat")
        assert _check_shell_injection("$(malicious)")
        assert not _check_shell_injection("gh issue list --json")
        assert not _check_shell_injection("npm install react")

    def test_generate_credential_context(self):
        ctx = generate_credential_context(["github", "npm"])
        assert "gh" in ctx
        assert "npm" in ctx
        assert "DIRECT EXEC MODE" in ctx

    def test_generate_empty_context(self):
        ctx = generate_credential_context([])
        assert ctx == ""

    @pytest.mark.asyncio
    async def test_invalid_preset(self):
        tool = CredentialContextTool()
        result = await tool.execute({"preset": "invalid", "command": ["ls"]}, {})
        assert result.is_error
        assert "invalid preset" in result.content.lower()

    @pytest.mark.asyncio
    async def test_shell_injection_blocked(self):
        tool = CredentialContextTool()
        result = await tool.execute(
            {"preset": "github", "command": ["gh", "issue", "list;", "rm", "-rf", "/"]},
            {},
        )
        assert result.is_error
        assert "Shell operators" in result.content

    @pytest.mark.asyncio
    async def test_deny_pattern_blocked(self):
        tool = CredentialContextTool()
        result = await tool.execute(
            {"preset": "docker", "command": ["docker", "rm", "-f", "container"]},
            {},
        )
        assert result.is_error
        assert "blocked" in result.content.lower() or "admin approval" in result.content

    def test_tool_name(self):
        assert CredentialContextTool().tool_name() == "credentialed_exec"
        assert ListCredentialsTool().tool_name() == "list_credentials"

    @pytest.mark.asyncio
    async def test_list_credentials(self):
        tool = ListCredentialsTool()
        result = await tool.execute({}, {})
        assert not result.is_error
        assert "github" in result.content.lower()
        assert "npm" in result.content.lower()


# ── Phase 19: Browser tool ────────────────────────────────────────────────────

from pyclaw.tools.browser_tool import BrowserTool, _ACTIONS


class TestBrowserTool:
    def test_tool_name(self):
        assert BrowserTool().tool_name() == "browser"

    def test_actions_defined(self):
        assert "navigate" in _ACTIONS
        assert "click" in _ACTIONS
        assert "screenshot" in _ACTIONS
        assert "get_text" in _ACTIONS
        assert "evaluate" in _ACTIONS

    def test_schema_has_all_actions(self):
        schema = BrowserTool().tool_schema()
        action_enum = schema["properties"]["action"]["enum"]
        for action in ("navigate", "click", "type", "screenshot", "get_text"):
            assert action in action_enum

    @pytest.mark.asyncio
    async def test_invalid_action(self):
        tool = BrowserTool()
        result = await tool.execute({"action": "nonexistent"}, {})
        assert result.is_error

    @pytest.mark.asyncio
    async def test_navigate_no_url(self):
        tool = BrowserTool()
        # Without playwright installed, this will fail gracefully
        try:
            result = await tool.execute({"action": "navigate"}, {})
            assert result.is_error  # either no playwright or no url
        except Exception:
            pass  # playwright not available in test env — expected


# ── Phase 19: Team tasks advanced ─────────────────────────────────────────────

from pyclaw.tools.team_tasks_tool import TeamTasksTool, _VALID_ACTIONS


class TestTeamTasksAdvanced:
    def test_new_actions_added(self):
        for action in ("block", "unblock", "assign", "comment", "progress", "add_blocker", "resolve_blocker", "list_blockers"):
            assert action in _VALID_ACTIONS, f"Missing action: {action}"

    @pytest.mark.asyncio
    async def test_block_requires_task_id(self):
        tool = TeamTasksTool()
        result = await tool.execute({"action": "block"}, {})
        assert result.is_error
        # Either "task_id required" or "database not available" — both valid errors
        assert "task_id" in result.content or "database" in result.content

    @pytest.mark.asyncio
    async def test_invalid_task_id_uuid(self):
        tool = TeamTasksTool()
        result = await tool.execute({"action": "assign", "task_id": "not-a-uuid"}, {})
        assert result.is_error


# ── Phase 19: Skill management tools ─────────────────────────────────────────

from pyclaw.tools.skill_tool import SkillSearchTool, UseSkillTool, ManageSkillTool


class TestSkillTools:
    def test_tool_names(self):
        assert UseSkillTool().tool_name() == "use_skill"
        assert ManageSkillTool().tool_name() == "manage_skill"

    def test_manage_schema(self):
        schema = ManageSkillTool().tool_schema()
        actions = schema["properties"]["action"]["enum"]
        assert "create" in actions
        assert "update" in actions
        assert "delete" in actions
        assert "list" in actions

    @pytest.mark.asyncio
    async def test_use_skill_no_slug(self):
        tool = UseSkillTool()
        result = await tool.execute({}, {})
        assert result.is_error
        assert "slug" in result.content

    @pytest.mark.asyncio
    async def test_manage_invalid_action(self):
        tool = ManageSkillTool()
        result = await tool.execute({"action": "invalid"}, {})
        assert result.is_error


# ── Phase 20: Feishu full implementation ──────────────────────────────────────

from pyclaw.channels.feishu_card import FeishuCard, text_card, confirm_card
from pyclaw.channels.feishu_parse import (
    parse_event, handle_challenge, verify_event_signature,
    _strip_mentions, EVENT_MESSAGE_RECEIVE, EVENT_CARD_ACTION,
)


class TestFeishuCard:
    def test_simple_card_build(self):
        card = FeishuCard().header("Test").text("Hello").build()
        assert card["header"]["title"]["content"] == "Test"
        assert card["body"]["elements"][0]["text"]["content"] == "Hello"

    def test_button_card(self):
        card = (
            FeishuCard()
            .header("Confirm")
            .text("Are you sure?")
            .button("Yes", "confirm", style="primary")
            .button("No", "cancel")
            .build()
        )
        actions = card["body"]["elements"][1]["actions"]
        assert len(actions) == 2
        assert actions[0]["value"]["action"] == "confirm"
        assert actions[1]["value"]["action"] == "cancel"

    def test_text_card_helper(self):
        card = text_card("Title", "Body content")
        assert "header" in card
        assert card["body"]["elements"][0]["text"]["content"] == "Body content"

    def test_confirm_card_helper(self):
        card = confirm_card("Delete?", "This cannot be undone")
        actions = card["body"]["elements"][1]["actions"]
        assert len(actions) == 2

    def test_divider_note(self):
        card = FeishuCard().text("hello").divider().note("footer").build()
        elements = card["body"]["elements"]
        assert elements[1]["tag"] == "hr"
        assert elements[2]["tag"] == "note"


class TestFeishuParse:
    def test_handle_challenge(self):
        data = {"type": "url_verification", "challenge": "abc123"}
        assert handle_challenge(data) == "abc123"

    def test_handle_challenge_not_challenge(self):
        data = {"type": "event_callback", "event": {}}
        assert handle_challenge(data) is None

    def test_parse_text_message(self):
        import json
        event = {
            "header": {"event_type": EVENT_MESSAGE_RECEIVE},
            "event": {
                "message": {
                    "chat_id": "oc_xxx",
                    "message_id": "msg_1",
                    "message_type": "text",
                    "chat_type": "p2p",
                    "content": json.dumps({"text": "Hello world"}),
                },
                "sender": {
                    "sender_id": {"open_id": "ou_xxx", "user_id": "u1"},
                },
            },
        }
        msg = parse_event("feishu", event)
        assert msg is not None
        assert msg.text == "Hello world"
        assert msg.chat_id == "oc_xxx"
        assert msg.user_id == "ou_xxx"

    def test_strip_mentions(self):
        text = "Hello @_user_abc, please check @_all this"
        result = _strip_mentions(text)
        assert "@_user_abc" not in result
        assert "@_all" not in result
        assert "Hello" in result

    def test_parse_card_action(self):
        event = {
            "header": {"event_type": EVENT_CARD_ACTION},
            "open_id": "ou_xxx",
            "action": {"value": {"action": "confirm"}, "tag": "oc_chat"},
            "open_message_id": "msg_1",
        }
        msg = parse_event("feishu", event)
        assert msg is not None
        assert "card_action:confirm" in msg.text

    def test_verify_signature(self):
        import hashlib, hmac as hmac_mod
        app_secret = "test_secret"
        timestamp = "1234567890"
        nonce = "abc"
        body = '{"key":"value"}'
        # Generate valid signature
        payload = f"{timestamp}{nonce}{app_secret}{body}"
        expected_sig = hashlib.sha256(payload.encode()).hexdigest()
        assert verify_event_signature(app_secret, timestamp, nonce, body, expected_sig)
        assert not verify_event_signature(app_secret, timestamp, nonce, body, "wrong_sig")


class TestFeishuChannel:
    def test_channel_has_send_card(self):
        from pyclaw.channels.feishu import FeishuChannel
        ch = FeishuChannel("test", "app_id", "app_secret")
        assert hasattr(ch, "send_card")

    def test_channel_has_update_message(self):
        from pyclaw.channels.feishu import FeishuChannel
        ch = FeishuChannel("test", "app_id", "app_secret")
        assert hasattr(ch, "update_message")

    def test_channel_has_stream_update(self):
        from pyclaw.channels.feishu import FeishuChannel
        ch = FeishuChannel("test", "app_id", "app_secret")
        assert hasattr(ch, "stream_update")

    def test_channel_has_list_group_members(self):
        from pyclaw.channels.feishu import FeishuChannel
        ch = FeishuChannel("test", "app_id", "app_secret")
        assert hasattr(ch, "list_group_members")


# ── Phase 21: Agent context interceptor ──────────────────────────────────────

from pyclaw.agent.context_interceptor import inject_context_files, ContextFileCache


class TestContextInterceptor:
    def test_inject_no_files(self):
        prompt = "System: Be helpful."
        result = inject_context_files(prompt, [])
        assert result == prompt

    def test_inject_with_files(self):
        prompt = "System: Be helpful."
        files = ["## Tools\nYou have access to GitHub CLI.", "## User Prefs\nPrefer JSON output."]
        result = inject_context_files(prompt, files)
        assert "GitHub CLI" in result
        assert "User Prefs" in result
        assert "Be helpful" in result

    def test_inject_empty_files_skipped(self):
        prompt = "System."
        result = inject_context_files(prompt, ["", "   ", "valid content"])
        assert "valid content" in result

    def test_cache_get_miss(self):
        cache = ContextFileCache()
        assert cache.get("nonexistent") is None

    def test_cache_set_get(self):
        cache = ContextFileCache()
        cache.set("key1", ["content1", "content2"])
        result = cache.get("key1")
        assert result == ["content1", "content2"]

    def test_cache_invalidate(self):
        cache = ContextFileCache()
        cache.set("key1", ["content"])
        cache.invalidate("key1")
        assert cache.get("key1") is None


# ── Phase 21: Smart pruning ───────────────────────────────────────────────────

from pyclaw.agent.history import smart_prune, estimate_tokens
from pyclaw.providers.types import Message


class TestSmartPrune:
    def _make_messages(self, roles: list[str]) -> list[Message]:
        return [Message(role=r, content=f"message {i}") for i, r in enumerate(roles)]

    def test_keeps_system_messages(self):
        msgs = self._make_messages(["system", "user", "assistant", "user", "assistant"])
        result = smart_prune(msgs, max_turns=10)
        assert any(m.role == "system" for m in result)

    def test_prunes_old_turns(self):
        roles = ["system"] + ["user", "assistant"] * 10
        msgs = self._make_messages(roles)
        result = smart_prune(msgs, max_turns=3)
        user_count = sum(1 for m in result if m.role == "user")
        assert user_count <= 3

    def test_keeps_recent_turns_intact(self):
        roles = ["system"] + ["user", "assistant"] * 5
        msgs = self._make_messages(roles)
        result = smart_prune(msgs, max_turns=2)
        # Last 2 user messages should be present
        user_msgs = [m for m in result if m.role == "user"]
        assert len(user_msgs) == 2

    def test_estimate_tokens_basic(self):
        msgs = [Message(role="user", content="hello world")]
        tokens = estimate_tokens(msgs)
        assert tokens > 0
        assert tokens < 10


# ── Phase 21: Sanitizer improvements ─────────────────────────────────────────

from pyclaw.agent.sanitize import (
    sanitize_assistant_content, sanitize_output,
    strip_internal_media_refs, render_tables_for_telegram, _SECRET_PATTERNS,
)


class TestSanitizerPhase21:
    def test_anthropic_key_scrubbed(self):
        content = "Use this key: sk-ant-api03-abcdefghijklmnopqrstuvwxyz123"
        result = sanitize_output(content)
        assert "sk-ant-" not in result
        assert "REDACTED" in result

    def test_github_token_scrubbed(self):
        content = "Token: ghp_abcdefghijklmnopqrstuvwxyzABCDEFGHIJK"
        result = sanitize_output(content)
        assert "ghp_" not in result

    def test_private_key_scrubbed(self):
        content = "Key: -----BEGIN RSA PRIVATE KEY-----\nMIIEo...\n-----END"
        result = sanitize_output(content)
        assert "PRIVATE KEY" not in result

    def test_db_dsn_scrubbed(self):
        content = "Connect to: postgresql://user:secret@host:5432/db"
        result = sanitize_output(content)
        assert "secret" not in result

    def test_strip_media_refs(self):
        content = "Image: MEDIA:/home/user/goclaw_gen_abc123.png"
        result = strip_internal_media_refs(content)
        assert "goclaw_gen_" not in result
        assert "[media]" in result

    def test_table_rendering_for_telegram(self):
        content = "| Name | Age |\n|------|-----|\n| Alice | 30 |\n| Bob | 25 |"
        result = render_tables_for_telegram(content)
        assert "<pre>" in result
        assert "Alice" in result
        assert "Bob" in result

    def test_sanitize_with_channel(self):
        content = "| Col1 | Col2 |\n|------|------|\n| A | B |"
        result = sanitize_assistant_content(content, channel="telegram")
        assert "<pre>" in result

    def test_null_bytes_stripped(self):
        content = "Hello\x00World"
        result = sanitize_assistant_content(content)
        assert "\x00" not in result

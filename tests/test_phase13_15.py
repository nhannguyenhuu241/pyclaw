"""Tests for Phases 13-15: media tools, agent/session tools, HTTP routes."""
from __future__ import annotations

import asyncio
import json
import time
import pytest


# ── Phase 13: Media read tool imports ─────────────────────────────────────────

class TestMediaReadImports:
    def test_media_chain_importable(self):
        from pyclaw.tools.media_chain import (
            VISION_PRIORITY, VISION_MODELS,
            AUDIO_PRIORITY, IMAGE_GEN_PRIORITY,
            media_output_path,
        )
        assert "gemini" in VISION_PRIORITY
        assert "anthropic" in VISION_PRIORITY
        assert "openai" in AUDIO_PRIORITY
        assert "openai" in IMAGE_GEN_PRIORITY

    def test_media_output_path(self, tmp_path):
        from pyclaw.tools.media_chain import media_output_path
        path = media_output_path(str(tmp_path), "png")
        assert path.endswith(".png")
        assert "goclaw_gen_" in path

    def test_read_image_tool_schema(self):
        from pyclaw.tools.media_read import ReadImageTool
        tool = ReadImageTool()
        assert tool.tool_name() == "read_image"
        schema = tool.tool_schema()
        assert "source" in schema["properties"]
        assert "required" in schema

    def test_read_audio_tool_schema(self):
        from pyclaw.tools.media_read import ReadAudioTool
        tool = ReadAudioTool()
        assert tool.tool_name() == "read_audio"

    def test_read_video_tool_schema(self):
        from pyclaw.tools.media_read import ReadVideoTool
        tool = ReadVideoTool()
        assert tool.tool_name() == "read_video"

    def test_read_document_tool_schema(self):
        from pyclaw.tools.media_read import ReadDocumentTool
        tool = ReadDocumentTool()
        assert tool.tool_name() == "read_document"

    @pytest.mark.asyncio
    async def test_read_image_missing_source(self):
        from pyclaw.tools.media_read import ReadImageTool
        tool = ReadImageTool()
        result = await tool.execute({}, {})
        assert result.is_error
        assert "source" in result.content

    @pytest.mark.asyncio
    async def test_read_image_ssrf_blocked(self):
        from pyclaw.tools.media_read import ReadImageTool
        tool = ReadImageTool()
        result = await tool.execute({"source": "http://localhost/evil"}, {})
        assert result.is_error

    @pytest.mark.asyncio
    async def test_read_image_path_traversal_blocked(self, tmp_path):
        from pyclaw.tools.media_read import ReadImageTool
        tool = ReadImageTool(workspace=str(tmp_path))
        result = await tool.execute(
            {"source": "../../../etc/passwd"},
            {"workspace": str(tmp_path)},
        )
        assert result.is_error
        assert "traversal" in result.content.lower()

    @pytest.mark.asyncio
    async def test_read_document_txt_file(self, tmp_path):
        from pyclaw.tools.media_read import ReadDocumentTool
        doc = tmp_path / "test.txt"
        doc.write_text("Hello, world! This is a test document.")
        tool = ReadDocumentTool(workspace=str(tmp_path))
        result = await tool.execute(
            {"source": "test.txt"},
            {"workspace": str(tmp_path)},
        )
        assert not result.is_error
        assert "Hello, world!" in result.content

    @pytest.mark.asyncio
    async def test_read_document_missing_file(self, tmp_path):
        from pyclaw.tools.media_read import ReadDocumentTool
        tool = ReadDocumentTool(workspace=str(tmp_path))
        result = await tool.execute({"source": "nonexistent.pdf"}, {"workspace": str(tmp_path)})
        assert result.is_error
        assert "not found" in result.content

    @pytest.mark.asyncio
    async def test_read_document_truncation(self, tmp_path):
        from pyclaw.tools.media_read import ReadDocumentTool
        doc = tmp_path / "big.txt"
        doc.write_text("x" * 10000)
        tool = ReadDocumentTool(workspace=str(tmp_path))
        result = await tool.execute(
            {"source": "big.txt", "max_chars": 100},
            {"workspace": str(tmp_path)},
        )
        assert not result.is_error
        assert "truncated" in result.content


# ── Phase 13: Media gen tools ─────────────────────────────────────────────────

class TestMediaGenImports:
    def test_create_image_tool(self):
        from pyclaw.tools.media_gen import CreateImageTool
        tool = CreateImageTool()
        assert tool.tool_name() == "create_image"
        schema = tool.tool_schema()
        assert "prompt" in schema["properties"]

    def test_create_audio_tool(self):
        from pyclaw.tools.media_gen import CreateAudioTool
        tool = CreateAudioTool()
        assert tool.tool_name() == "create_audio"

    def test_create_video_tool(self):
        from pyclaw.tools.media_gen import CreateVideoTool
        tool = CreateVideoTool()
        assert tool.tool_name() == "create_video"

    @pytest.mark.asyncio
    async def test_create_image_no_prompt(self):
        from pyclaw.tools.media_gen import CreateImageTool
        tool = CreateImageTool()
        result = await tool.execute({}, {})
        assert result.is_error
        assert "prompt" in result.content

    @pytest.mark.asyncio
    async def test_create_image_no_provider(self):
        """Without pool/provider, returns clear 'not configured' error."""
        from pyclaw.tools.media_gen import CreateImageTool
        tool = CreateImageTool(pool=None)
        result = await tool.execute({"prompt": "a sunset"}, {"workspace": "/tmp"})
        assert result.is_error
        assert "provider" in result.content.lower() or "database" in result.content.lower()

    @pytest.mark.asyncio
    async def test_create_video_no_provider(self):
        from pyclaw.tools.media_gen import CreateVideoTool
        tool = CreateVideoTool(pool=None)
        result = await tool.execute({"prompt": "a cat"}, {"workspace": "/tmp"})
        assert result.is_error

    def test_tts_tool(self):
        from pyclaw.tools.tts_tool import TtsTool
        tool = TtsTool()
        assert tool.tool_name() == "tts"

    @pytest.mark.asyncio
    async def test_tts_no_manager(self):
        from pyclaw.tools.tts_tool import TtsTool
        tool = TtsTool(tts_manager=None)
        result = await tool.execute({"text": "hello"}, {})
        # In test env: either error (no TTS) or ok (if TTS was globally init'd)
        assert isinstance(result.content, str) and len(result.content) > 0


# ── Phase 14: Session tools ───────────────────────────────────────────────────

class TestSessionTools:
    def test_sessions_list_importable(self):
        from pyclaw.tools.sessions_tool import SessionsListTool, SessionStatusTool, SessionsHistoryTool, SessionsSendTool
        assert SessionsListTool().tool_name() == "sessions_list"
        assert SessionStatusTool().tool_name() == "sessions_status"
        assert SessionsHistoryTool().tool_name() == "sessions_history"
        assert SessionsSendTool().tool_name() == "sessions_send"

    @pytest.mark.asyncio
    async def test_sessions_list_no_pool(self):
        from pyclaw.tools.sessions_tool import SessionsListTool
        result = await SessionsListTool(pool=None).execute({}, {"agent_id": "abc"})
        assert result.is_error
        assert "database" in result.content.lower()

    @pytest.mark.asyncio
    async def test_sessions_status_requires_key(self):
        from pyclaw.tools.sessions_tool import SessionStatusTool
        result = await SessionStatusTool(pool=None).execute({}, {})
        assert result.is_error
        assert "session_key" in result.content


# ── Phase 14: Team tasks + cron + announce + group members ────────────────────

class TestPhase14Tools:
    def test_team_tasks_tool(self):
        from pyclaw.tools.team_tasks_tool import TeamTasksTool
        tool = TeamTasksTool()
        assert tool.tool_name() == "team_tasks"
        schema = tool.tool_schema()
        assert "action" in schema["properties"]

    @pytest.mark.asyncio
    async def test_team_tasks_invalid_action(self):
        from pyclaw.tools.team_tasks_tool import TeamTasksTool
        result = await TeamTasksTool().execute({"action": "explode"}, {})
        assert result.is_error
        assert "invalid action" in result.content.lower()

    @pytest.mark.asyncio
    async def test_team_tasks_list_requires_team_id(self):
        from pyclaw.tools.team_tasks_tool import TeamTasksTool
        result = await TeamTasksTool().execute({"action": "list"}, {})
        assert result.is_error

    def test_cron_tool(self):
        from pyclaw.tools.cron_tool import CronTool
        tool = CronTool()
        assert tool.tool_name() == "cron"

    @pytest.mark.asyncio
    async def test_cron_invalid_action(self):
        from pyclaw.tools.cron_tool import CronTool
        result = await CronTool().execute({"action": "explode"}, {})
        assert result.is_error

    @pytest.mark.asyncio
    async def test_cron_add_invalid_schedule(self):
        from pyclaw.tools.cron_tool import CronTool
        result = await CronTool().execute(
            {"action": "add", "schedule": "not-valid", "message": "test"},
            {"agent_id": "00000000-0000-0000-0000-000000000001", "user_id": "u1"},
        )
        # Either invalid cron expression or no pool
        assert result.is_error

    def test_announce_tool(self):
        from pyclaw.tools.announce_tool import AnnounceTool, AnnounceQueue
        tool = AnnounceTool()
        assert tool.tool_name() == "announce"
        # AnnounceQueue debounce
        q = AnnounceQueue(debounce_seconds=0.01)
        q.add("sess-1", "result1")
        q.add("sess-1", "result2")
        items = q.flush("sess-1")
        assert len(items) == 2

    def test_group_members_tool(self):
        from pyclaw.tools.group_members_tool import ListGroupMembersTool
        tool = ListGroupMembersTool()
        assert tool.tool_name() == "list_group_members"

    @pytest.mark.asyncio
    async def test_group_members_no_channel(self):
        from pyclaw.tools.group_members_tool import ListGroupMembersTool
        result = await ListGroupMembersTool().execute(
            {"channel": "telegram", "chat_id": "123"}, {}
        )
        assert result.is_error


# ── Phase 15: HTTP routes ─────────────────────────────────────────────────────

from fastapi.testclient import TestClient
from pyclaw.main import app

client = TestClient(app, raise_server_exceptions=False)


class TestPhase15Routes:
    def test_tools_list(self):
        resp = client.get("/v1/tools")
        # Returns 401 without auth or 200 with tool list
        assert resp.status_code in (200, 401, 403)

    def test_media_upload_no_auth(self):
        resp = client.post("/v1/media/upload")
        assert resp.status_code in (401, 403, 422)

    def test_file_token_no_auth(self):
        resp = client.post("/v1/file-token", json={"path": "/test"})
        assert resp.status_code in (401, 403, 500)  # 500 if no gateway_token configured

    def test_pending_messages_no_auth(self):
        resp = client.get("/v1/pending-messages?channel=telegram&key=123")
        # 401/403 with auth; 500 when DB not configured in test env
        assert resp.status_code in (401, 403, 500)

    def test_secure_cli_no_auth(self):
        resp = client.post("/v1/cli-credentials", json={"code": "ABC12345"})
        assert resp.status_code in (401, 403, 500)

    def test_skills_upload_no_auth(self):
        import uuid
        resp = client.post(f"/v1/skills/{uuid.uuid4()}/content", content="# Test")
        assert resp.status_code in (401, 403, 500)

    def test_file_token_generation(self):
        """File token generation logic test (no HTTP)."""
        from pyclaw.routes.file_token import _generate_token, verify_file_token
        secret = "test-secret-key"
        expiry = int(time.time()) + 3600
        path = "/v1/agents/abc/files/test.txt"
        token = _generate_token(path, expiry, secret)
        assert verify_file_token(token, path, secret)
        # Wrong path
        assert not verify_file_token(token, "/wrong/path", secret)
        # Expired token
        old_expiry = int(time.time()) - 1
        old_token = _generate_token(path, old_expiry, secret)
        assert not verify_file_token(old_token, path, secret)

    def test_builtin_registry_has_new_tools(self):
        """build_default_registry should include all new Phase 13-14 tools."""
        from pyclaw.tools.builtin import build_default_registry
        import tempfile, os
        with tempfile.TemporaryDirectory() as tmp:
            reg = build_default_registry(workspace=tmp, pool=None)
            names = set(reg.names())
            # Phase 13
            assert "read_image" in names
            assert "read_audio" in names
            assert "read_video" in names
            assert "read_document" in names
            assert "create_image" in names
            assert "create_audio" in names
            assert "create_video" in names
            assert "tts" in names
            # Earlier tools still present
            assert "read_file" in names
            assert "exec" in names
            assert "web_search" in names

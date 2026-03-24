"""Wave 5 tests: permissions, i18n, cache, skills, BM25, TTS, sandbox, MCP, KG, tracing."""
from __future__ import annotations

import asyncio
import time
import pytest


# ── Permissions ───────────────────────────────────────────────────────────────

from pyclaw.permissions.policy import (
    PolicyEngine, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER,
    SCOPE_ADMIN, SCOPE_READ, SCOPE_WRITE, ALL_SCOPES, valid_scope,
)


class TestPermissions:
    def test_roles_ranked(self):
        engine = PolicyEngine()
        assert engine.role_rank(ROLE_ADMIN) > engine.role_rank(ROLE_OPERATOR)
        assert engine.role_rank(ROLE_OPERATOR) > engine.role_rank(ROLE_VIEWER)
        assert engine.role_rank("unknown") == 0

    def test_has_role(self):
        engine = PolicyEngine()
        assert engine.has_role(ROLE_ADMIN, ROLE_ADMIN)
        assert engine.has_role(ROLE_ADMIN, ROLE_OPERATOR)
        assert engine.has_role(ROLE_ADMIN, ROLE_VIEWER)
        assert engine.has_role(ROLE_OPERATOR, ROLE_OPERATOR)
        assert engine.has_role(ROLE_OPERATOR, ROLE_VIEWER)
        assert not engine.has_role(ROLE_VIEWER, ROLE_OPERATOR)
        assert not engine.has_role(ROLE_VIEWER, ROLE_ADMIN)

    def test_owner_bypasses_all(self):
        engine = PolicyEngine(owner_ids=["owner-1"])
        # Even admin methods allowed for owner
        ok, reason = engine.can_access_method("owner-1", ROLE_VIEWER, "admin.users")
        assert ok

    def test_admin_method_requires_admin(self):
        engine = PolicyEngine()
        ok, reason = engine.can_access_method("user-1", ROLE_OPERATOR, "admin.users")
        assert not ok
        assert "admin" in reason

    def test_operator_method_requires_operator(self):
        engine = PolicyEngine()
        ok, _ = engine.can_access_method("user-1", ROLE_VIEWER, "agents.create")
        assert not ok

        ok, _ = engine.can_access_method("user-1", ROLE_OPERATOR, "agents.create")
        assert ok

    def test_regular_method_allowed_all(self):
        engine = PolicyEngine()
        ok, _ = engine.can_access_method("user-1", ROLE_VIEWER, "agents.list")
        assert ok

    def test_scope_check(self):
        engine = PolicyEngine()
        assert engine.check_scope([SCOPE_ADMIN], SCOPE_WRITE)  # admin grants all
        assert engine.check_scope([SCOPE_READ, SCOPE_WRITE], SCOPE_WRITE)
        assert not engine.check_scope([SCOPE_READ], SCOPE_WRITE)

    def test_valid_scope(self):
        for scope in ALL_SCOPES:
            assert valid_scope(scope)
        assert not valid_scope("invalid.scope")

    def test_filter_tools_deny(self):
        engine = PolicyEngine()
        result = engine.filter_allowed_tools(["exec", "web", "memory"], [], ["exec"])
        assert "exec" not in result
        assert "web" in result

    def test_filter_tools_allow(self):
        engine = PolicyEngine()
        result = engine.filter_allowed_tools(["exec", "web", "memory"], ["web", "memory"], [])
        assert result == ["web", "memory"]


# ── i18n ──────────────────────────────────────────────────────────────────────

from pyclaw.i18n.catalog import T, MSG_NOT_FOUND, MSG_UNAUTHORIZED, MSG_AGENT_NOT_FOUND


class TestI18n:
    def test_english_translation(self):
        result = T("en", MSG_UNAUTHORIZED)
        assert result == "unauthorized"

    def test_english_with_args(self):
        result = T("en", MSG_NOT_FOUND, "agent", "my-agent")
        assert "agent" in result
        assert "my-agent" in result

    def test_vietnamese_translation(self):
        result = T("vi", MSG_UNAUTHORIZED)
        assert result == "không được phép"

    def test_chinese_translation(self):
        result = T("zh", MSG_UNAUTHORIZED)
        assert result == "未授权"

    def test_fallback_to_english(self):
        result = T("fr", MSG_UNAUTHORIZED)  # French not in catalog
        assert result == "unauthorized"  # falls back to English

    def test_missing_key_returns_key(self):
        result = T("en", "nonexistent.key")
        assert result == "nonexistent.key"

    def test_format_error_graceful(self):
        # Too many args — should not raise
        result = T("en", MSG_UNAUTHORIZED, "extra", "args")
        assert isinstance(result, str)


# ── Cache ─────────────────────────────────────────────────────────────────────

from pyclaw.cache.memory import MemoryCache


class TestMemoryCache:
    def test_set_get(self):
        cache = MemoryCache(default_ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_miss_returns_none(self):
        cache = MemoryCache()
        assert cache.get("nonexistent") is None

    def test_ttl_expiry(self):
        cache = MemoryCache()
        cache.set("key", "val", ttl=0.05)
        assert cache.get("key") == "val"
        time.sleep(0.1)
        assert cache.get("key") is None

    def test_delete(self):
        cache = MemoryCache()
        cache.set("k", "v")
        assert cache.delete("k")
        assert cache.get("k") is None
        assert not cache.delete("k")  # already deleted

    def test_clear(self):
        cache = MemoryCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert len(cache) == 0

    def test_evict_expired(self):
        cache = MemoryCache()
        cache.set("expired", "v", ttl=0.01)
        cache.set("live", "v", ttl=60)
        time.sleep(0.05)
        evicted = cache.evict_expired()
        assert evicted == 1
        assert cache.get("live") == "v"

    def test_len(self):
        cache = MemoryCache()
        cache.set("a", 1, ttl=60)
        cache.set("b", 2, ttl=60)
        assert len(cache) == 2


# ── Skills loader ─────────────────────────────────────────────────────────────

from pyclaw.skills.loader import _parse_skill, SkillMeta, _slugify


class TestSkillLoader:
    def test_parse_with_frontmatter(self):
        raw = """---
name: My Skill
description: Does something useful
version: 2
tags: [ai, utility]
---
# Content here
This is the skill body.
"""
        meta = _parse_skill(raw)
        assert meta is not None
        assert meta.name == "My Skill"
        assert meta.slug == "my-skill"
        assert meta.description == "Does something useful"
        assert meta.version == 2
        assert "ai" in meta.tags
        assert "utility" in meta.tags
        assert "Content here" in meta.content

    def test_parse_no_frontmatter(self):
        raw = "# Simple skill\nJust content, no frontmatter."
        meta = _parse_skill(raw, file_path="/skills/simple-skill/SKILL.md")
        assert meta is not None
        assert "simple-skill" in meta.slug
        assert "Simple skill" in meta.content or "Just content" in meta.content

    def test_slugify(self):
        assert _slugify("My Skill Name") == "my-skill-name"
        assert _slugify("Hello World!") == "hello-world"
        assert _slugify("already-slug") == "already-slug"
        assert _slugify("UPPER CASE") == "upper-case"


# ── BM25 search ───────────────────────────────────────────────────────────────

from pyclaw.skills.search import bm25_search, _tokenize, _bm25_scores


class TestBM25Search:
    def _make_skill(self, name: str, description: str) -> SkillMeta:
        m = SkillMeta()
        m.name = name
        m.slug = name.lower().replace(" ", "-")
        m.description = description
        return m

    def test_tokenize(self):
        tokens = _tokenize("Hello World! test_123")
        assert "hello" in tokens
        assert "world" in tokens
        assert "test" in tokens

    def test_search_relevant(self):
        skills = [
            self._make_skill("Code Reviewer", "Reviews Python and Go code"),
            self._make_skill("Email Sender", "Sends emails via SMTP"),
            self._make_skill("Database Admin", "Manages PostgreSQL databases"),
        ]
        results = bm25_search("python code review", skills)
        assert len(results) > 0
        top_skill, top_score = results[0]
        assert "code" in top_skill.name.lower() or "code" in top_skill.description.lower()

    def test_search_no_match(self):
        skills = [self._make_skill("Email Sender", "Sends emails")]
        results = bm25_search("quantum physics spacecraft", skills)
        assert len(results) == 0  # min_score filter

    def test_search_empty_query(self):
        skills = [self._make_skill("Test", "Description")]
        assert bm25_search("", skills) == []
        assert bm25_search("query", []) == []

    def test_bm25_scores_length(self):
        corpus = [["hello", "world"], ["python", "code"], ["foo", "bar"]]
        scores = _bm25_scores(["hello", "world"], corpus)
        assert len(scores) == 3
        assert scores[0] > scores[1]  # first doc matches better


# ── Bootstrap loader ──────────────────────────────────────────────────────────

from pyclaw.bootstrap.loader import load_system_files, _DEFAULT_SOUL, _DEFAULT_IDENTITY


class TestBootstrap:
    def test_load_defaults_when_no_dir(self, tmp_path):
        files = load_system_files(str(tmp_path))
        # With bundled templates, soul and identity come from templates/ dir or defaults
        assert files.soul  # non-empty
        assert files.identity  # non-empty

    def test_load_custom_soul(self, tmp_path):
        bootstrap = tmp_path / "bootstrap"
        bootstrap.mkdir()
        (bootstrap / "SOUL.md").write_text("Custom soul content")
        files = load_system_files(str(tmp_path))
        assert files.soul == "Custom soul content"

    def test_extra_files_loaded(self, tmp_path):
        bootstrap = tmp_path / "bootstrap"
        bootstrap.mkdir()
        (bootstrap / "CUSTOM.md").write_text("extra context")
        files = load_system_files(str(tmp_path))
        assert "CUSTOM" in files.extra


# ── TTS providers ─────────────────────────────────────────────────────────────

from pyclaw.tts.manager import OpenAITTS, ElevenLabsTTS, EdgeTTS, MiniMaxTTS, TTSManager


class TestTTSManager:
    def test_provider_names(self):
        assert OpenAITTS("key").name == "openai"
        assert ElevenLabsTTS("key").name == "elevenlabs"
        assert EdgeTTS().name == "edge"
        assert MiniMaxTTS("key", "group").name == "minimax"

    def test_manager_register_and_list(self):
        mgr = TTSManager()
        mgr.register(OpenAITTS("key"))
        mgr.register(EdgeTTS())
        assert set(mgr.available()) == {"openai", "edge"}

    def test_manager_missing_provider(self):
        mgr = TTSManager()
        with pytest.raises(ValueError, match="not configured"):
            asyncio.run(mgr.synthesize("nonexistent", "hello"))


# ── Sandbox ───────────────────────────────────────────────────────────────────

from pyclaw.sandbox.docker import DockerSandbox, _LANG_IMAGES, _LANG_CMD


class TestSandbox:
    def test_lang_images_defined(self):
        assert "python" in _LANG_IMAGES
        assert "javascript" in _LANG_IMAGES
        assert "bash" in _LANG_IMAGES

    def test_lang_commands_defined(self):
        assert "python" in _LANG_CMD
        assert "bash" in _LANG_CMD

    @pytest.mark.asyncio
    async def test_run_no_docker_sdk(self, monkeypatch):
        import sys
        monkeypatch.setitem(sys.modules, "docker", None)
        sandbox = DockerSandbox()
        result = await sandbox.run("print('hi')", "python")
        assert not result.ok
        assert "docker" in result.stderr.lower()


# ── MCP Bridge ────────────────────────────────────────────────────────────────

from pyclaw.mcp.bridge import MCPBridge, MCPTool, MCPToolResult, HttpMCPClient


class TestMCPBridge:
    def test_empty_bridge_tools(self):
        bridge = MCPBridge()
        assert bridge.available_tools() == []

    @pytest.mark.asyncio
    async def test_call_unknown_tool(self):
        bridge = MCPBridge()
        result = await bridge.call_tool("nonexistent", {})
        assert result.is_error
        assert "not found" in result.content

    def test_add_stdio_client(self):
        bridge = MCPBridge()
        bridge.add_stdio("test-server", ["echo", "hi"])
        assert "test-server" in bridge._clients

    def test_add_http_client(self):
        bridge = MCPBridge()
        bridge.add_http("http-server", "http://localhost:8080")
        assert "http-server" in bridge._clients


# ── OAuth manager ─────────────────────────────────────────────────────────────

from pyclaw.oauth.manager import OAuthManager, OAuthProvider, OAuthToken
import time as time_mod


class TestOAuth:
    def test_get_auth_url(self):
        mgr = OAuthManager()
        provider = OAuthProvider(
            name="github",
            client_id="client-id",
            client_secret="secret",
            auth_url="https://github.com/login/oauth/authorize",
            token_url="https://github.com/login/oauth/access_token",
            scopes=["repo", "user"],
            redirect_uri="http://localhost/callback",
        )
        mgr.register_provider(provider)
        url = mgr.get_auth_url("github", "user-1")
        assert "github.com" in url
        assert "client_id=client-id" in url
        assert "state=" in url

    def test_invalid_state_returns_none(self):
        mgr = OAuthManager()
        import asyncio
        result = asyncio.run(mgr.handle_callback("github", "code", "invalid-state"))
        assert result is None

    def test_token_expiry(self):
        token = OAuthToken(
            provider="test", user_id="u1",
            access_token="tok",
            expires_at=time_mod.time() - 100,  # already expired
        )
        assert token.is_expired()

        token2 = OAuthToken(
            provider="test", user_id="u1",
            access_token="tok",
            expires_at=time_mod.time() + 3600,
        )
        assert not token2.is_expired()


# ── Tracing ───────────────────────────────────────────────────────────────────

from pyclaw.tracing.otel import setup_tracing, trace_span


class TestTracing:
    def test_setup_without_endpoint(self):
        # No GOCLAW_OTEL_ENDPOINT set → disabled
        enabled = setup_tracing("test-service")
        assert not enabled

    @pytest.mark.asyncio
    async def test_trace_span_noop(self):
        # Without OTel configured, should be a no-op
        async with trace_span("test-span") as span:
            assert span is None  # no-op when disabled

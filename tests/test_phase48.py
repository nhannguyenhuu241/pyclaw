"""Phase 48 tests: Config package (models, loader, tenant_paths, normalize, secrets, hotreload)."""
from __future__ import annotations

import os
import pytest
from uuid import UUID


# ── Models ────────────────────────────────────────────────────────────────────

from pyclaw.config_pkg.models import (
    Settings, ProvidersConfig, ChannelsConfig, TelegramConfig,
    AgentDefaults, SubagentsConfig, ProviderConfig,
)


class TestModels:
    def test_settings_defaults(self):
        s = Settings()
        assert s.data_dir == ""
        assert s.agents.defaults.max_tool_iterations == 20
        assert s.agents.defaults.agent_type == "open"
        assert s.gateway.port == 18791

    def test_providers_config_has_any_false(self):
        p = ProvidersConfig()
        p.claude_cli.cli_path = ""   # clear default
        assert not p.has_any_provider()

    def test_providers_config_has_any_true(self):
        p = ProvidersConfig()
        p.anthropic.api_key = "sk-test"
        assert p.has_any_provider()

    def test_providers_api_base_for_type(self):
        p = ProvidersConfig()
        p.openai.api_base = "https://api.example.com"
        assert p.api_base_for_type("openai") == "https://api.example.com"
        assert p.api_base_for_type("unknown_type") == ""


# ── Loader ────────────────────────────────────────────────────────────────────

from pyclaw.config_pkg.loader import load, get, reset


class TestLoader:
    def setup_method(self):
        reset()

    def test_load_defaults(self):
        s = load()
        assert s.data_dir == "~/.goclaw/data"
        assert s.agents.defaults.workspace == "~/.goclaw/workspace"

    def test_load_env_gateway_token(self, monkeypatch):
        reset()
        monkeypatch.setenv("GOCLAW_GATEWAY_TOKEN", "test-token-123")
        s = load()
        assert s.gateway.token == "test-token-123"

    def test_load_env_anthropic_key(self, monkeypatch):
        reset()
        monkeypatch.setenv("GOCLAW_ANTHROPIC_API_KEY", "sk-ant-test")
        s = load()
        assert s.providers.anthropic.api_key == "sk-ant-test"

    def test_load_env_telegram_token(self, monkeypatch):
        reset()
        monkeypatch.setenv("GOCLAW_TELEGRAM_TOKEN", "tg-token-abc")
        s = load()
        assert s.channels.telegram.token == "tg-token-abc"

    def test_get_returns_same_instance(self):
        a = get()
        b = get()
        assert a is b

    def test_reset_clears_cache(self):
        a = load()
        reset()
        b = load()
        assert a is not b

    def test_load_from_json5(self, tmp_path, monkeypatch):
        reset()
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text('{"data_dir": "/tmp/test-data", "gateway": {"host": "127.0.0.1"}}')
        monkeypatch.setenv("GOCLAW_CONFIG", str(cfg_file))
        s = load()
        assert s.data_dir == "/tmp/test-data"
        assert s.gateway.host == "127.0.0.1"


# ── Normalize ─────────────────────────────────────────────────────────────────

from pyclaw.config_pkg.normalize import normalize_agent_id, DEFAULT_AGENT_ID


class TestNormalizeAgentID:
    def test_valid_already(self):
        assert normalize_agent_id("my-agent") == "my-agent"

    def test_uppercase_lowercased(self):
        assert normalize_agent_id("MyAgent") == "myagent"

    def test_spaces_replaced(self):
        result = normalize_agent_id("Hello World")
        assert " " not in result
        assert result == "hello-world"

    def test_special_chars(self):
        result = normalize_agent_id("Agent@v2.0!")
        assert all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in result)

    def test_empty_returns_default(self):
        assert normalize_agent_id("") == DEFAULT_AGENT_ID
        assert normalize_agent_id("   ") == DEFAULT_AGENT_ID

    def test_max_64_chars(self):
        result = normalize_agent_id("a" * 100)
        assert len(result) <= 64

    def test_leading_trailing_dashes_stripped(self):
        result = normalize_agent_id("!hello!")
        assert not result.startswith("-")
        assert not result.endswith("-")

    def test_valid_with_numbers(self):
        assert normalize_agent_id("agent-v2") == "agent-v2"


# ── Tenant paths ──────────────────────────────────────────────────────────────

from pyclaw.config_pkg.tenant_paths import (
    MASTER_TENANT_ID, tenant_data_dir, tenant_workspace,
    tenant_team_dir, tenant_skills_store_dir, tenant_media_dir,
)


class TestTenantPaths:
    _OTHER = UUID("11111111-1111-1111-1111-111111111111")

    def test_master_tenant_returns_data_dir(self):
        assert tenant_data_dir("/data", MASTER_TENANT_ID, "master") == "/data"

    def test_other_tenant_slug_path(self):
        result = tenant_data_dir("/data", self._OTHER, "acme")
        assert result.endswith("/acme")
        assert "tenants" in result

    def test_workspace_master(self):
        assert tenant_workspace("/ws", MASTER_TENANT_ID, "master") == "/ws"

    def test_workspace_tenant(self):
        result = tenant_workspace("/ws", self._OTHER, "acme")
        assert "tenants" in result
        assert result.endswith("acme")

    def test_team_dir(self):
        team_id = UUID("22222222-2222-2222-2222-222222222222")
        result = tenant_team_dir("/data", self._OTHER, "acme", team_id)
        assert "teams" in result
        assert str(team_id) in result

    def test_skills_store_dir(self):
        result = tenant_skills_store_dir("/data", self._OTHER, "acme")
        assert result.endswith("skills-store")

    def test_media_dir(self):
        result = tenant_media_dir("/data", self._OTHER, "acme")
        assert result.endswith("media")

    def test_path_traversal_prevention(self):
        """Malicious slug should not escape tenants/ directory."""
        result = tenant_data_dir("/data", self._OTHER, "../../../etc")
        # Must not point above /data/tenants/
        assert "/data/tenants/" in result + "/"
        assert "etc/passwd" not in result


# ── Secrets / masked copy ─────────────────────────────────────────────────────

from pyclaw.config_pkg.secrets import masked_copy

_MASK = "***"


class TestMaskedCopy:
    def test_api_key_masked(self):
        s = Settings()
        s.providers.anthropic.api_key = "real-key"
        m = masked_copy(s)
        assert m.providers.anthropic.api_key == _MASK

    def test_gateway_token_masked(self):
        s = Settings()
        s.gateway.token = "secret-token"
        m = masked_copy(s)
        assert m.gateway.token == _MASK

    def test_telegram_token_masked(self):
        s = Settings()
        s.channels.telegram.token = "tg-secret"
        m = masked_copy(s)
        assert m.channels.telegram.token == _MASK

    def test_empty_fields_stay_empty(self):
        s = Settings()
        m = masked_copy(s)
        assert m.gateway.token == ""
        assert m.providers.anthropic.api_key == ""

    def test_original_unchanged(self):
        s = Settings()
        s.providers.openai.api_key = "original"
        masked_copy(s)
        assert s.providers.openai.api_key == "original"

    def test_db_dsn_masked(self):
        s = Settings()
        s.database.postgres_dsn = "postgres://user:pass@host/db"
        m = masked_copy(s)
        assert m.database.postgres_dsn == _MASK

    def test_feishu_secrets_masked(self):
        s = Settings()
        s.channels.feishu.app_secret = "feishu-secret"
        s.channels.feishu.encrypt_key = "encrypt-key"
        m = masked_copy(s)
        assert m.channels.feishu.app_secret == _MASK
        assert m.channels.feishu.encrypt_key == _MASK


# ── ConfigWatcher ─────────────────────────────────────────────────────────────

import asyncio
from pyclaw.config_pkg.hotreload import ConfigWatcher


class TestConfigWatcher:
    @pytest.mark.asyncio
    async def test_stop_before_start_noop(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text("{}")
        watcher = ConfigWatcher(str(cfg))
        await watcher.stop()   # should not raise

    @pytest.mark.asyncio
    async def test_register_handler(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text("{}")
        watcher = ConfigWatcher(str(cfg))
        called = []
        watcher.on_change(lambda c: called.append(c))
        assert len(watcher._handlers) == 1

    @pytest.mark.asyncio
    async def test_start_and_stop(self, tmp_path):
        cfg = tmp_path / "config.json"
        cfg.write_text("{}")
        watcher = ConfigWatcher(str(cfg))
        await watcher.start()
        assert watcher._task is not None
        await watcher.stop()
        assert watcher._task is None

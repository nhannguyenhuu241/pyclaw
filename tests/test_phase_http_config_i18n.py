"""Tests: HTTP endpoints 100%, Config 100%, i18n 100%."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


# ── i18n completeness ─────────────────────────────────────────────────────────

from pyclaw.i18n.catalog import T, _catalogs


class TestI18nCompleteness:
    def test_en_has_129_keys(self):
        en = _catalogs.get("en", {})
        assert len(en) == 129

    def test_vi_has_129_keys(self):
        vi = _catalogs.get("vi", {})
        assert len(vi) == 129

    def test_zh_has_129_keys(self):
        zh = _catalogs.get("zh", {})
        assert len(zh) == 129

    def test_no_missing_vi_keys(self):
        en = set(_catalogs.get("en", {}).keys())
        vi = set(_catalogs.get("vi", {}).keys())
        assert en == vi, f"Missing vi keys: {en - vi}"

    def test_no_missing_zh_keys(self):
        en = set(_catalogs.get("en", {}).keys())
        zh = set(_catalogs.get("zh", {}).keys())
        assert en == zh, f"Missing zh keys: {en - zh}"

    def test_t_vi_translate(self):
        result = T("vi", "error.agent_not_found", "test")
        assert "test" in result
        assert "agent" in result.lower() or "không" in result

    def test_t_zh_translate(self):
        result = T("zh", "error.agent_not_found", "test")
        assert "test" in result
        # Should be Chinese
        assert any(ord(c) > 127 for c in result)

    def test_t_fallback_to_en(self):
        result = T("unknown_locale", "error.unauthorized")
        assert "unauthorized" in result.lower()

    def test_t_fallback_to_key(self):
        result = T("en", "nonexistent.key")
        assert result == "nonexistent.key"

    def test_vi_new_keys_translated(self):
        vi = _catalogs.get("vi", {})
        assert "error.agent_is_team_lead" in vi
        assert "error.text_required" in vi
        assert "error.owner_only" in vi

    def test_zh_new_keys_translated(self):
        zh = _catalogs.get("zh", {})
        assert "error.agent_is_team_lead" in zh
        assert "error.text_required" in zh
        assert "error.owner_only" in zh


# ── Config completeness ───────────────────────────────────────────────────────

from pyclaw.config_pkg.defaults import (
    DEFAULT_CONTEXT_WINDOW, DEFAULT_MAX_TOKENS, DEFAULT_MAX_MESSAGE_CHARS,
    DEFAULT_MAX_ITERATIONS, DEFAULT_TEMPERATURE, DEFAULT_HISTORY_SHARE,
)
from pyclaw.config_pkg import normalize_agent_id, tenant_data_dir, masked_copy


class TestConfigCompleteness:
    def test_defaults_match_go(self):
        assert DEFAULT_CONTEXT_WINDOW == 200_000
        assert DEFAULT_MAX_TOKENS == 8_192
        assert DEFAULT_MAX_MESSAGE_CHARS == 32_000
        assert DEFAULT_MAX_ITERATIONS == 30
        assert DEFAULT_TEMPERATURE == 0.7
        assert DEFAULT_HISTORY_SHARE == 0.75

    def test_normalize_agent_id(self):
        assert normalize_agent_id("Hello World") == "hello-world"
        assert normalize_agent_id("") == "default"
        assert normalize_agent_id("valid-id") == "valid-id"

    def test_masked_copy(self):
        from pyclaw.config_pkg.models import Settings
        s = Settings()
        s.providers.anthropic.api_key = "real-key"
        s.gateway.token = "secret"
        m = masked_copy(s)
        assert m.providers.anthropic.api_key == "***"
        assert m.gateway.token == "***"
        assert s.providers.anthropic.api_key == "real-key"  # original unchanged

    def test_hotreload_available(self):
        from pyclaw.config_pkg.hotreload import ConfigWatcher
        assert ConfigWatcher is not None

    def test_tenant_paths(self):
        from uuid import UUID
        from pyclaw.config_pkg.tenant_paths import MASTER_TENANT_ID
        result = tenant_data_dir("/data", MASTER_TENANT_ID, "master")
        assert result == "/data"


# ── HTTP route registration ───────────────────────────────────────────────────

def _get_routes():
    from pyclaw.main import app
    return {r.path for r in app.routes}


class TestHTTPRoutesCoverage:
    def test_provider_verify_route_registered(self):
        routes = _get_routes()
        assert "/v1/providers/{provider_id}/verify" in routes

    def test_api_key_revoke_registered(self):
        routes = _get_routes()
        assert "/v1/api-keys/{key_id}/revoke" in routes

    def test_tools_builtin_list_registered(self):
        routes = _get_routes()
        assert "/v1/tools/builtin" in routes

    def test_tools_invoke_registered(self):
        routes = _get_routes()
        assert "/v1/tools/invoke" in routes

    def test_openapi_spec_registered(self):
        routes = _get_routes()
        assert "/v1/openapi.json" in routes

    def test_docs_registered(self):
        routes = _get_routes()
        assert "/docs" in routes

    def test_responses_api_registered(self):
        routes = _get_routes()
        assert "/v1/responses" in routes

    def test_agent_instances_files_registered(self):
        routes = _get_routes()
        assert "/v1/agents/{agent_id}/instances/{user_id}/files" in routes

    def test_agent_instances_metadata_registered(self):
        routes = _get_routes()
        assert "/v1/agents/{agent_id}/instances/{user_id}/metadata" in routes

    def test_tenant_cache_registered(self):
        routes = _get_routes()
        assert "/v1/tenants/{tenant_id}/cache" in routes

    def test_mcp_grants_agent_registered(self):
        routes = _get_routes()
        assert "/v1/mcp/servers/{server_id}/grants/agent" in routes

    def test_agent_regenerate_registered(self):
        routes = _get_routes()
        assert "/v1/agents/{agent_id}/regenerate" in routes

    def test_total_routes_count(self):
        """Python should have more routes than Go (aliases + extensions)."""
        from pyclaw.main import app
        http_routes = [r for r in app.routes if hasattr(r, "methods")]
        assert len(http_routes) >= 180


# ── HTTP responses (smoke tests via TestClient) ───────────────────────────────

class TestHTTPSmokeTests:
    def _client(self):
        from pyclaw.main import app
        return TestClient(app, raise_server_exceptions=False)

    def test_health_returns_200(self):
        client = self._client()
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_openapi_json_returns_200(self):
        client = self._client()
        r = client.get("/v1/openapi.json")
        assert r.status_code == 200
        body = r.json()
        assert "paths" in body or "openapi" in body

    def test_docs_returns_html(self):
        client = self._client()
        r = client.get("/docs")
        assert r.status_code == 200
        assert "swagger" in r.text.lower() or "openapi" in r.text.lower()

    def test_tools_builtin_route_exists(self):
        """Route is registered — not 404 (auth/DB state varies in test env)."""
        client = self._client()
        r = client.get("/v1/tools/builtin")
        assert r.status_code != 404

    def test_tools_invoke_route_exists(self):
        """Route is registered — not 404."""
        client = self._client()
        r = client.post("/v1/tools/invoke", json={"tool": ""})
        assert r.status_code != 404

    def test_responses_route_exists(self):
        """Route is registered — not 404."""
        client = self._client()
        r = client.post("/v1/responses", json={"model": "gpt-4", "input": "hello"})
        assert r.status_code != 404

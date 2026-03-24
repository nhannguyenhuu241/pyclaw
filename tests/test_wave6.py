"""Wave 6 smoke tests — final integration checks for decommission readiness."""
from __future__ import annotations

import importlib
import sys
import pytest


# ── Module import smoke tests ─────────────────────────────────────────────────

CORE_MODULES = [
    "pyclaw.config",
    "pyclaw.db",
    "pyclaw.auth",
    "pyclaw.main",
    "pyclaw.store.models",
    "pyclaw.store.protocols",
    "pyclaw.store.pg.agents",
    "pyclaw.store.pg.sessions",
    "pyclaw.store.pg.skills",
    "pyclaw.store.pg.cron",
    "pyclaw.store.pg.memory",
    "pyclaw.agent.loop",
    "pyclaw.agent.types",
    "pyclaw.agent.history",
    "pyclaw.agent.systemprompt",
    "pyclaw.agent.input_guard",
    "pyclaw.agent.sanitize",
    "pyclaw.providers.types",
    "pyclaw.providers.anthropic",
    "pyclaw.providers.openai_compat",
    "pyclaw.providers.dashscope",
    "pyclaw.providers.gemini",
    "pyclaw.providers.ollama",
    "pyclaw.providers.retry",
    "pyclaw.providers.factory",
    "pyclaw.providers.costs",
    "pyclaw.tools.registry",
    "pyclaw.tools.builtin",
    "pyclaw.ws.protocol",
    "pyclaw.ws.bus",
    "pyclaw.ws.client",
    "pyclaw.ws.router",
    "pyclaw.ws.ratelimit",
    "pyclaw.ws.methods.chat",
    "pyclaw.ws.methods.agents",
    "pyclaw.ws.methods.misc",
    "pyclaw.scheduler.lanes",
    "pyclaw.scheduler.scheduler",
    "pyclaw.cron.service",
    "pyclaw.channels.protocol",
    "pyclaw.channels.manager",
    "pyclaw.channels.format",
    "pyclaw.channels.telegram",
    "pyclaw.channels.discord",
    "pyclaw.channels.slack",
    "pyclaw.channels.feishu",
    "pyclaw.channels.whatsapp",
    "pyclaw.channels.zalo_oa",
    "pyclaw.channels.zalo_personal",
    "pyclaw.permissions.policy",
    "pyclaw.i18n.catalog",
    "pyclaw.cache.memory",
    "pyclaw.bootstrap.loader",
    "pyclaw.bootstrap.seeder",
    "pyclaw.skills.loader",
    "pyclaw.skills.search",
    "pyclaw.tts.manager",
    "pyclaw.sandbox.docker",
    "pyclaw.oauth.manager",
    "pyclaw.knowledgegraph.store",
    "pyclaw.mcp.bridge",
    "pyclaw.browser.client",
    "pyclaw.tracing.otel",
    "pyclaw.cli.app",
]


class TestModuleImports:
    @pytest.mark.parametrize("module", CORE_MODULES)
    def test_module_imports(self, module: str):
        """All core modules must import without error."""
        mod = importlib.import_module(module)
        assert mod is not None


# ── Config smoke test ────────────────────────────────────────────────────────

class TestConfigSmoke:
    def test_config_loads(self):
        from pyclaw.config import load
        # Reset cached config first
        import pyclaw.config as cfg_mod
        cfg_mod._settings = None
        cfg = load()
        assert cfg is not None
        assert cfg.gateway.port == 18791

    def test_config_defaults_safe(self):
        from pyclaw.config import get
        import pyclaw.config as cfg_mod
        cfg_mod._settings = None
        cfg = get()
        # Secrets should not have defaults in config
        # (they come from env only, empty string is the default)
        assert isinstance(cfg.gateway.token, str)
        assert isinstance(cfg.encryption_key, str)


# ── Crypto round-trip ────────────────────────────────────────────────────────

class TestCryptoSmoke:
    def test_encrypt_decrypt(self):
        from pyclaw.crypto import encrypt, decrypt
        key = "a" * 32
        plaintext = "secret API key"
        ciphertext = encrypt(plaintext, key)
        recovered = decrypt(ciphertext, key)
        assert recovered == plaintext


# ── FastAPI app structure ────────────────────────────────────────────────────

class TestAppStructure:
    def test_app_has_routers(self):
        from pyclaw.main import app
        routes = [r.path for r in app.routes]
        assert "/health" in routes
        assert any("/v1/agents" in r for r in routes)
        assert any("/ws" in r for r in routes)

    def test_app_version(self):
        from pyclaw.main import app
        assert app.version in ("0.4.0", "0.5.0")

    def test_health_endpoint(self):
        from fastapi.testclient import TestClient
        from pyclaw.main import app
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"


# ── All waves API surface integrity ──────────────────────────────────────────

class TestAPIIntegrity:
    def test_ws_protocol_constants(self):
        from pyclaw.ws.protocol import PROTOCOL_VERSION, FRAME_REQ, FRAME_RES, FRAME_EVENT
        assert PROTOCOL_VERSION == 3
        assert FRAME_REQ == "req"
        assert FRAME_RES == "res"
        assert FRAME_EVENT == "event"

    def test_scheduler_default_lanes(self):
        from pyclaw.scheduler.lanes import default_lanes, LANE_MAIN, LANE_CRON
        lanes = {l.name for l in default_lanes()}
        assert LANE_MAIN in lanes
        assert LANE_CRON in lanes

    def test_permissions_roles_defined(self):
        from pyclaw.permissions.policy import ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER
        assert ROLE_ADMIN == "admin"
        assert ROLE_OPERATOR == "operator"
        assert ROLE_VIEWER == "viewer"

    def test_i18n_all_locales(self):
        from pyclaw.i18n.catalog import T, MSG_UNAUTHORIZED
        for locale in ("en", "vi", "zh"):
            result = T(locale, MSG_UNAUTHORIZED)
            assert isinstance(result, str)
            assert len(result) > 0

    def test_channel_protocol_abc(self):
        from pyclaw.channels.protocol import Channel
        import inspect
        assert inspect.isabstract(Channel)

    def test_tts_providers_importable(self):
        from pyclaw.tts.manager import OpenAITTS, ElevenLabsTTS, EdgeTTS, MiniMaxTTS
        # All provider classes instantiable
        assert OpenAITTS("key").name == "openai"
        assert ElevenLabsTTS("key").name == "elevenlabs"
        assert EdgeTTS().name == "edge"
        assert MiniMaxTTS("key", "g").name == "minimax"

    def test_mcp_bridge_importable(self):
        from pyclaw.mcp.bridge import MCPBridge, StdioMCPClient, HttpMCPClient
        bridge = MCPBridge()
        assert len(bridge.available_tools()) == 0

    def test_cli_app_importable(self):
        from pyclaw.cli.app import app
        assert app is not None

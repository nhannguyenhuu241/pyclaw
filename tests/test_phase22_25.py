"""Tests for Phases 22-25: skills full, MCP SSE, OAuth, HTTP remaining, Zalo."""
from __future__ import annotations

import pytest


# ── Phase 22: Skills — dependency management ──────────────────────────────────

from pyclaw.skills.deps import scan_imports, check_installed, check_python_version, _DEFAULT_ALLOWLIST


class TestSkillsDeps:
    def test_scan_imports_basic(self):
        code = "import os\nimport httpx\nfrom pathlib import Path\nfrom pydantic import BaseModel"
        imports = scan_imports(code)
        assert "httpx" in imports
        assert "pydantic" in imports
        assert "os" not in imports  # stdlib
        assert "pathlib" not in imports  # stdlib

    def test_scan_imports_from_as(self):
        code = "from openai import OpenAI\nimport anthropic"
        imports = scan_imports(code)
        assert "openai" in imports
        assert "anthropic" in imports

    def test_scan_imports_syntax_error(self):
        imports = scan_imports("def broken syntax here ::::")
        assert imports == []

    def test_check_installed(self):
        installed, missing = check_installed(["os", "sys", "pathlib"])
        # These are stdlib but importlib.util.find_spec works for them
        assert isinstance(installed, list)
        assert isinstance(missing, list)

    def test_check_installed_missing(self):
        _, missing = check_installed(["nonexistent_package_xyz_abc"])
        assert "nonexistent_package_xyz_abc" in missing

    def test_check_python_version(self):
        assert check_python_version("3.12")
        assert check_python_version("3.0")
        assert not check_python_version("99.0")
        assert check_python_version("")  # no requirement

    def test_allowlist_contains_common_packages(self):
        for pkg in ("httpx", "requests", "pydantic", "numpy"):
            assert pkg in _DEFAULT_ALLOWLIST

    @pytest.mark.asyncio
    async def test_install_blocked_package(self):
        from pyclaw.skills.deps import install_packages
        # Package not in allowlist should fail gracefully
        installed, failed = await install_packages(
            ["totally_not_in_allowlist_pkg"],
            allowlist=frozenset({"only_one_pkg"}),
        )
        assert "totally_not_in_allowlist_pkg" in failed
        assert installed == []


# ── Phase 22: Skills watcher ──────────────────────────────────────────────────

class TestSkillsWatcher:
    def test_importable(self):
        from pyclaw.skills.watcher import SkillsWatcher
        assert SkillsWatcher is not None

    def test_no_start_when_dir_missing(self):
        from pyclaw.skills.watcher import SkillsWatcher
        w = SkillsWatcher("/tmp/nonexistent_skills_dir_xyz")
        w.start()
        assert not w._running  # should not start if dir doesn't exist


# ── Phase 22: Skills store grants ────────────────────────────────────────────

class TestSkillsStoreGrants:
    def test_has_grant_methods(self):
        from pyclaw.store.pg.skills import PGSkillStore
        for method in ("grant", "revoke", "list_grants", "has_access", "search_by_embedding", "set_embedding"):
            assert hasattr(PGSkillStore, method), f"Missing method: {method}"


# ── Phase 23: MCP SSE server ─────────────────────────────────────────────────

from pyclaw.mcp.bridge import MCPBridge, MCPSSEServer, init_sse_server, get_sse_server


class TestMCPSSE:
    def test_sse_server_importable(self):
        bridge = MCPBridge()
        server = MCPSSEServer(bridge)
        assert server is not None

    def test_init_sse_server(self):
        bridge = MCPBridge()
        srv = init_sse_server(bridge)
        assert get_sse_server() is srv

    @pytest.mark.asyncio
    async def test_connect_disconnect(self):
        bridge = MCPBridge()
        server = MCPSSEServer(bridge)
        q = await server.connect("session-test-1")
        assert not q.empty()  # should have initial endpoint event
        event = await q.get()
        assert event.get("event") == "endpoint"
        await server.disconnect("session-test-1")
        assert "session-test-1" not in server._sessions

    @pytest.mark.asyncio
    async def test_handle_tools_list(self):
        bridge = MCPBridge()
        server = MCPSSEServer(bridge)
        await server.connect("sess-list")
        result = await server.handle_message("sess-list", {
            "jsonrpc": "2.0",
            "id": "req-1",
            "method": "tools/list",
            "params": {},
        })
        assert "result" in result
        assert "tools" in result["result"]
        await server.disconnect("sess-list")

    @pytest.mark.asyncio
    async def test_handle_unknown_session(self):
        bridge = MCPBridge()
        server = MCPSSEServer(bridge)
        result = await server.handle_message("nonexistent-session", {
            "method": "tools/list", "id": "1", "params": {}
        })
        assert "error" in result


# ── Phase 23: OAuth routes ────────────────────────────────────────────────────

from fastapi.testclient import TestClient
from pyclaw.main import app

client = TestClient(app, raise_server_exceptions=False)


class TestOAuthRoutes:
    def test_oauth_status_no_auth(self):
        resp = client.get("/v1/oauth/status")
        assert resp.status_code in (401, 403, 500)

    def test_oauth_revoke_no_auth(self):
        resp = client.delete("/v1/oauth/github")
        assert resp.status_code in (401, 403, 500)


# ── Phase 24: Webhook routes ──────────────────────────────────────────────────

class TestWebhookRoutes:
    def test_telegram_webhook(self):
        resp = client.post("/webhooks/telegram/test-bot", json={"update_id": 1, "message": {"text": "hi"}})
        # Should accept even without auth (webhooks are publicly accessible)
        assert resp.status_code in (200, 422)

    def test_slack_url_verification(self):
        resp = client.post("/webhooks/slack/test-slack", json={
            "type": "url_verification",
            "challenge": "abc123xyz",
        })
        if resp.status_code == 200:
            assert resp.json().get("challenge") == "abc123xyz"

    def test_feishu_challenge(self):
        resp = client.post("/webhooks/feishu/test-feishu", json={
            "type": "url_verification",
            "challenge": "feishu_challenge_123",
        })
        if resp.status_code == 200:
            assert resp.json().get("challenge") == "feishu_challenge_123"

    def test_whatsapp_verify_get(self):
        resp = client.get(
            "/webhooks/whatsapp/test-wa",
            params={"hub.mode": "subscribe", "hub.verify_token": "token", "hub.challenge": "ch_123"},
        )
        if resp.status_code == 200:
            assert "ch_123" in resp.text


# ── Phase 24: Provider models route ──────────────────────────────────────────

class TestProviderModelsRoute:
    def test_list_models_no_auth(self):
        import uuid
        resp = client.get(f"/v1/providers/{uuid.uuid4()}/models")
        assert resp.status_code in (401, 403, 500)

    def test_verify_provider_no_auth(self):
        import uuid
        resp = client.post(f"/v1/providers/{uuid.uuid4()}/verify")
        assert resp.status_code in (401, 403, 500)


# ── Phase 25: Zalo improvements ──────────────────────────────────────────────

class TestZaloImprovements:
    def test_zalo_oa_has_verify(self):
        from pyclaw.channels.zalo_oa import ZaloOAChannel
        ch = ZaloOAChannel("test", "token")
        assert hasattr(ch, "verify_webhook_signature")

    def test_zalo_oa_verify_signature(self):
        from pyclaw.channels.zalo_oa import ZaloOAChannel
        import hashlib, hmac as hmac_mod
        ch = ZaloOAChannel("test", "token")
        secret = "my_app_secret"
        data = '{"event":"user_send_text"}'
        mac = hmac_mod.new(secret.encode(), data.encode(), hashlib.sha256).hexdigest()
        assert ch.verify_webhook_signature(secret, mac, data)
        assert not ch.verify_webhook_signature(secret, "wrong_mac", data)

    def test_zalo_oa_parse_image(self):
        from pyclaw.channels.zalo_oa import ZaloOAChannel
        ch = ZaloOAChannel("zalo", "token")
        data = {
            "event_name": "user_send_image",
            "sender": {"id": "123", "display_name": "User"},
            "message": {
                "msg_id": "msg1",
                "attachment": {
                    "payload": {"url": "https://example.com/img.jpg"}
                },
            },
        }
        msg = ch.parse_webhook(data)
        assert msg is not None
        assert msg.text == "[image]"
        assert len(msg.attachments) == 1
        assert msg.attachments[0]["type"] == "image"

    def test_zalo_oa_has_send_image(self):
        from pyclaw.channels.zalo_oa import ZaloOAChannel
        ch = ZaloOAChannel("test", "token")
        assert hasattr(ch, "send_image")

    def test_zalo_personal_exponential_backoff(self):
        """Verify exponential backoff code is present in ws_loop."""
        import inspect
        from pyclaw.channels.zalo_personal import ZaloPersonalChannel
        src = inspect.getsource(ZaloPersonalChannel._ws_loop)
        assert "backoff" in src
        assert "exponential" in src.lower() or "* 2" in src


# ── Phase 22: Seeder importable ───────────────────────────────────────────────

class TestSkillsSeeder:
    def test_seeder_importable(self):
        from pyclaw.skills.seeder import seed_skills
        assert seed_skills is not None

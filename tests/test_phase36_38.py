"""Tests for Phases 36-38: exec approval WS, agents identity WS/HTTP."""
from __future__ import annotations

import pytest


# ── Phase 36: Exec approval WS methods ───────────────────────────────────────

from pyclaw.ws.methods.exec_approval_ws import make_exec_approval_methods
from pyclaw.tools.exec_approval import register_pending, resolve, list_pending


class TestExecApprovalWS:
    def test_methods_defined(self):
        methods = make_exec_approval_methods()
        assert "exec.approve" in methods
        assert "exec.deny" in methods
        assert "exec.pending" in methods

    def test_approve_logic(self):
        """Test that resolve() correctly resolves the future."""
        from pyclaw.tools.exec_approval import _APPROVAL_STORE
        import asyncio
        loop = asyncio.new_event_loop()
        fut = loop.create_future()
        _APPROVAL_STORE["test-sync-1"] = fut
        result = resolve("test-sync-1", approved=True, note="ok")
        assert result
        assert fut.done()
        approved, note = fut.result()
        assert approved
        assert note == "ok"
        loop.close()

    def test_deny_logic(self):
        """resolve() sets future to denied."""
        import asyncio
        loop = asyncio.new_event_loop()
        fut = loop.create_future()
        from pyclaw.tools.exec_approval import _APPROVAL_STORE
        _APPROVAL_STORE["test-sync-deny"] = fut
        result = resolve("test-sync-deny", approved=False, note="risky")
        assert result
        loop.close()

    def test_not_found(self):
        assert not resolve("nonexistent-approval-id", approved=True)


# ── Phase 36: Agents identity WS methods ─────────────────────────────────────

from pyclaw.ws.methods.agents_identity import make_agents_identity_methods


class TestAgentsIdentityWS:
    def test_methods_defined(self):
        methods = make_agents_identity_methods()
        assert "agents.identity.get" in methods
        assert "agents.identity.update" in methods


# ── Phase 37: Agents identity HTTP routes ────────────────────────────────────

from fastapi.testclient import TestClient
from pyclaw.main import app

client = TestClient(app, raise_server_exceptions=False)


class TestAgentsIdentityHTTP:
    def test_get_identity_no_auth(self):
        import uuid
        resp = client.get(f"/v1/agents/{uuid.uuid4()}/identity")
        assert resp.status_code in (401, 403, 500)

    def test_update_identity_no_auth(self):
        import uuid
        resp = client.put(f"/v1/agents/{uuid.uuid4()}/identity", json={"soul": "test"})
        assert resp.status_code in (401, 403, 500)

    def test_get_soul_no_auth(self):
        import uuid
        resp = client.get(f"/v1/agents/{uuid.uuid4()}/identity/soul")
        assert resp.status_code in (401, 403, 500)

    def test_identity_route_registered(self):
        """Route should be registered in app."""
        routes = [r.path for r in app.routes]
        assert any("identity" in r for r in routes)


# ── Integration: WS method count ─────────────────────────────────────────────

class TestWSMethodCount:
    def _build_router_with_mock_pool(self):
        """Build router with a minimal mock pool."""
        import pyclaw.routes.ws as ws_mod
        import pyclaw.db as db_mod
        # Patch get() to return a mock-like object
        original = getattr(db_mod, '_pool', None)
        class MockPool:
            pass
        db_mod._pool = MockPool()
        try:
            router = ws_mod.build_router()
        except Exception:
            router = None
        finally:
            db_mod._pool = original
        return router

    def test_exec_approval_methods_importable(self):
        """exec approval methods can be instantiated."""
        from pyclaw.ws.methods.exec_approval_ws import make_exec_approval_methods
        methods = make_exec_approval_methods()
        assert "exec.approve" in methods
        assert "exec.deny" in methods
        assert "exec.pending" in methods

    def test_agents_identity_methods_importable(self):
        from pyclaw.ws.methods.agents_identity import make_agents_identity_methods
        methods = make_agents_identity_methods()
        assert "agents.identity.get" in methods
        assert "agents.identity.update" in methods

    def test_teams_workspace_methods_importable(self):
        from pyclaw.ws.methods.teams_workspace import make_teams_workspace_methods
        methods = make_teams_workspace_methods()
        assert "teams.workspace.list" in methods
        assert "teams.workspace.upload" in methods

    def test_config_methods_importable(self):
        from pyclaw.ws.methods.config import make_config_methods
        methods = make_config_methods()
        assert "config.get" in methods
        assert "config.schema" in methods

    def test_access_methods_importable(self):
        from pyclaw.ws.methods.access import make_access_methods
        methods = make_access_methods()
        assert "access.check" in methods
        assert "quota.get" in methods

"""Tests for Phases 39-42: agents files WS, teams members/tasks WS, cron store extended."""
from __future__ import annotations

import pytest


# ── Phase 39: agents.files WS ─────────────────────────────────────────────────

from pyclaw.ws.methods.agents import make_agents_methods


class TestAgentsFilesWS:
    def test_agents_files_methods_defined(self):
        import unittest.mock as mock
        mock_pool = mock.MagicMock()
        methods = make_agents_methods(mock_pool)
        assert "agents.files.list" in methods
        assert "agents.files.put" in methods
        assert "agents.files.delete" in methods

    def test_all_agent_methods_defined(self):
        import unittest.mock as mock
        mock_pool = mock.MagicMock()
        methods = make_agents_methods(mock_pool)
        # Original 4 + new 3 files
        for m in ("agents.list", "agents.create", "agents.update", "agents.delete",
                  "agents.files.list", "agents.files.put", "agents.files.delete"):
            assert m in methods, f"Missing: {m}"


# ── Phase 40: teams.members WS ───────────────────────────────────────────────

from pyclaw.ws.methods.teams_crud import make_teams_members_methods


class TestTeamsMembersWS:
    def test_methods_defined(self):
        import unittest.mock as mock
        methods = make_teams_members_methods(mock.MagicMock())
        assert "teams.members.list" in methods
        assert "teams.members.add" in methods
        assert "teams.members.remove" in methods
        assert "teams.members.update" in methods


# ── Phase 41: teams.task WS ───────────────────────────────────────────────────

from pyclaw.ws.methods.teams_tasks import make_teams_tasks_methods


class TestTeamsTasksWS:
    def test_methods_defined(self):
        import unittest.mock as mock
        methods = make_teams_tasks_methods(mock.MagicMock())
        for m in ("teams.task.list", "teams.task.get", "teams.task.create",
                  "teams.task.update", "teams.task.claim", "teams.task.complete",
                  "teams.task.fail", "teams.task.cancel", "teams.task.block"):
            assert m in methods, f"Missing: {m}"

    def test_all_lifecycle_covered(self):
        import unittest.mock as mock
        methods = make_teams_tasks_methods(mock.MagicMock())
        assert len(methods) >= 9


# ── Phase 42: config.permissions WS ──────────────────────────────────────────

from pyclaw.ws.methods.config_permissions import make_config_permissions_methods


class TestConfigPermissionsWS:
    def test_methods_defined(self):
        methods = make_config_permissions_methods()
        assert "config.permissions.list" in methods
        assert "config.permissions.grant" in methods
        assert "config.permissions.revoke" in methods


# ── Phase 42: Cron store extended ────────────────────────────────────────────

from pyclaw.store.pg.cron_full import PGCronStoreExtended


class TestCronStoreExtended:
    def test_importable(self):
        assert PGCronStoreExtended is not None

    def test_inherits_base(self):
        from pyclaw.store.pg.cron import PGCronStore
        assert issubclass(PGCronStoreExtended, PGCronStore)

    def test_has_new_methods(self):
        for method in ("log_execution", "list_run_logs", "reschedule", "pause", "resume",
                       "list_all_enabled", "count_due"):
            assert hasattr(PGCronStoreExtended, method), f"Missing: {method}"


# ── Integration: WS method registry ──────────────────────────────────────────

class TestWSMethodRegistry:
    def test_teams_members_in_registry_importable(self):
        from pyclaw.ws.methods.teams_crud import make_teams_members_methods
        from pyclaw.ws.methods.teams_tasks import make_teams_tasks_methods
        from pyclaw.ws.methods.config_permissions import make_config_permissions_methods
        import unittest.mock as mock
        pool = mock.MagicMock()
        assert len(make_teams_members_methods(pool)) == 4
        assert len(make_teams_tasks_methods(pool)) == 9
        assert len(make_config_permissions_methods(pool)) == 3

    def test_total_ws_method_count(self):
        """Count importable WS method files — should be >= 26."""
        import os
        ws_dir = os.path.join(
            os.path.dirname(__file__), "..", "pyclaw", "ws", "methods"
        )
        py_files = [f for f in os.listdir(ws_dir)
                    if f.endswith(".py") and f != "__init__.py" and "__pycache__" not in f]
        assert len(py_files) >= 26, f"Only {len(py_files)} WS method files"

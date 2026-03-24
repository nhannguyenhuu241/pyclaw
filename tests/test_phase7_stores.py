"""Phase 7 tests — Store completeness: model validation, import checks, query builders."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest

# ── Model imports ─────────────────────────────────────────────────────────────

from pyclaw.store.models import (
    AgentData, SessionData, SkillData, APIKeyData,
    LLMProviderData, ChannelInstanceData, TenantData, TenantUserData,
    ContactData, PairingRequestData, PairedDeviceData,
    PendingMessageData, AgentLinkData, ActivityLogData, HeartbeatData,
    MCPServerData, ConfigSecretData, ConfigPermissionData,
    UsageSnapshotData, TraceData, BuiltinToolData, SecureCLIData,
    TenantConfigData, TeamData, TeamTaskData,
)


class TestModelDefaults:
    """All models must instantiate with defaults without raising."""

    def test_llm_provider(self):
        p = LLMProviderData(name="test", provider_type="openai")
        assert p.name == "test"
        assert p.enabled is True
        assert p.api_key == ""

    def test_channel_instance(self):
        ci = ChannelInstanceData(name="bot", channel_type="telegram")
        assert ci.enabled is True
        assert ci.credentials is None

    def test_tenant(self):
        t = TenantData(name="Acme", slug="acme")
        assert t.status == "active"

    def test_tenant_user(self):
        tu = TenantUserData(user_id="u1", role="operator")
        assert tu.role == "operator"

    def test_contact(self):
        c = ContactData(sender_id="123", channel_type="telegram")
        assert c.display_name == ""

    def test_pairing_request(self):
        pr = PairingRequestData(code="ABC12345", sender_id="u1", channel="telegram")
        assert pr.code == "ABC12345"

    def test_paired_device(self):
        pd = PairedDeviceData(sender_id="u1", channel="telegram")
        assert pd.channel == "telegram"

    def test_pending_message(self):
        pm = PendingMessageData(channel_name="telegram", history_key="key", body="hi")
        assert pm.is_summary is False

    def test_agent_link(self):
        al = AgentLinkData(direction="outbound", status="active")
        assert al.max_concurrent == 1

    def test_activity_log(self):
        al = ActivityLogData(actor_type="user", actor_id="u1", action="create")
        assert al.entity_type == ""

    def test_heartbeat(self):
        hb = HeartbeatData(interval_sec=3600)
        assert hb.enabled is True
        assert hb.timezone == "UTC"

    def test_mcp_server(self):
        ms = MCPServerData(name="test", transport="stdio")
        assert ms.enabled is True

    def test_config_secret(self):
        cs = ConfigSecretData(key="db_pass", value="secret")
        assert cs.key == "db_pass"

    def test_config_permission(self):
        cp = ConfigPermissionData(subject="admin", action="write", resource="*")
        assert cp.action == "write"

    def test_usage_snapshot(self):
        us = UsageSnapshotData(provider="anthropic", model="claude-3")
        assert us.input_tokens == 0
        assert us.total_cost == 0.0

    def test_trace(self):
        td = TraceData(provider="anthropic", model="claude-3")
        assert td.cost == 0.0

    def test_builtin_tool(self):
        bt = BuiltinToolData(tool_name="exec")
        assert bt.enabled is True

    def test_secure_cli(self):
        sc = SecureCLIData(state="configured")
        assert sc.state == "configured"

    def test_tenant_config(self):
        tc = TenantConfigData(config_key="max_agents", config_value=10)
        assert tc.config_value == 10

    def test_team(self):
        team = TeamData(name="Alpha Team")
        assert team.status == "active"

    def test_team_task(self):
        task = TeamTaskData(title="Implement feature X")
        assert task.status == "pending"
        assert task.priority == 0


# ── Protocol imports ──────────────────────────────────────────────────────────

from pyclaw.store.protocols import (
    AgentStore, SessionStore, SkillStore, APIKeyStore,
    LLMProviderStore, ChannelInstanceStore, TenantStore,
    ContactStore, PairingStore, PendingMessageStore,
    AgentLinkStore, ActivityStore, HeartbeatStore,
    MCPServerStore, ConfigSecretStore, ConfigPermissionStore,
    UsageSnapshotStore, TraceStore, BuiltinToolStore,
    SecureCLIStore, TenantConfigStore, TeamStore,
)


class TestProtocolsImportable:
    def test_all_protocols_defined(self):
        protocols = [
            AgentStore, SessionStore, SkillStore, APIKeyStore,
            LLMProviderStore, ChannelInstanceStore, TenantStore,
            ContactStore, PairingStore, PendingMessageStore,
            AgentLinkStore, ActivityStore, HeartbeatStore,
            MCPServerStore, ConfigSecretStore, ConfigPermissionStore,
            UsageSnapshotStore, TraceStore, BuiltinToolStore,
            SecureCLIStore, TenantConfigStore, TeamStore,
        ]
        assert len(protocols) == 22
        for p in protocols:
            assert p is not None


# ── Store file imports ────────────────────────────────────────────────────────

class TestStoreImports:
    def test_providers_importable(self):
        from pyclaw.store.pg.providers import PGLLMProviderStore
        assert PGLLMProviderStore is not None

    def test_channel_instances_importable(self):
        from pyclaw.store.pg.channel_instances import PGChannelInstanceStore
        assert PGChannelInstanceStore is not None

    def test_tenants_importable(self):
        from pyclaw.store.pg.tenants import PGTenantStore
        assert PGTenantStore is not None

    def test_contacts_importable(self):
        from pyclaw.store.pg.contacts import PGContactStore
        assert PGContactStore is not None

    def test_pairing_importable(self):
        from pyclaw.store.pg.pairing import PGPairingStore, _gen_code
        code = _gen_code()
        assert len(code) == 8
        assert code.isalnum()
        assert code == code.upper()

    def test_pending_messages_importable(self):
        from pyclaw.store.pg.pending_messages import PGPendingMessageStore
        assert PGPendingMessageStore is not None

    def test_agent_links_importable(self):
        from pyclaw.store.pg.agent_links import PGAgentLinkStore
        assert PGAgentLinkStore is not None

    def test_activity_importable(self):
        from pyclaw.store.pg.activity import PGActivityStore
        assert PGActivityStore is not None

    def test_heartbeat_importable(self):
        from pyclaw.store.pg.heartbeat import PGHeartbeatStore
        assert PGHeartbeatStore is not None

    def test_mcp_servers_importable(self):
        from pyclaw.store.pg.mcp_servers import PGMCPServerStore
        assert PGMCPServerStore is not None

    def test_config_secrets_importable(self):
        from pyclaw.store.pg.config_secrets import PGConfigSecretsStore
        assert PGConfigSecretsStore is not None

    def test_config_permissions_importable(self):
        from pyclaw.store.pg.config_permissions import PGConfigPermissionStore
        assert PGConfigPermissionStore is not None

    def test_tracing_importable(self):
        from pyclaw.store.pg.tracing import PGTraceStore
        assert PGTraceStore is not None

    def test_snapshots_importable(self):
        from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
        assert PGUsageSnapshotStore is not None

    def test_builtin_tools_importable(self):
        from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
        assert PGBuiltinToolStore is not None

    def test_secure_cli_importable(self):
        from pyclaw.store.pg.secure_cli import PGSecureCLIStore
        assert PGSecureCLIStore is not None

    def test_tenant_configs_importable(self):
        from pyclaw.store.pg.tenant_configs import PGTenantConfigStore
        assert PGTenantConfigStore is not None

    def test_teams_importable(self):
        from pyclaw.store.pg.teams import PGTeamStore
        assert PGTeamStore is not None


# ── Sessions store expansion ──────────────────────────────────────────────────

from pyclaw.store.pg.sessions import PGSessionStore, _row_to_session


class TestSessionStoreAPI:
    def test_has_full_crud_methods(self):
        store = PGSessionStore.__dict__
        for method in ("list", "get", "get_by_id", "create", "update", "delete", "reset", "count"):
            assert method in store, f"Missing method: {method}"


# ── Skills store expansion ────────────────────────────────────────────────────

from pyclaw.store.pg.skills import PGSkillStore


class TestSkillStoreAPI:
    def test_has_full_crud_methods(self):
        store = PGSkillStore.__dict__
        for method in ("list", "get", "get_by_slug", "create", "update", "delete", "hard_delete", "get_content", "set_content"):
            assert method in store, f"Missing method: {method}"


# ── API Key store expansion ───────────────────────────────────────────────────

from pyclaw.store.pg.api_keys import PGAPIKeyStore


class TestAPIKeyStoreAPI:
    def test_has_full_crud_methods(self):
        store = PGAPIKeyStore.__dict__
        for method in ("get_by_hash", "update_last_used", "list", "create", "revoke", "get"):
            assert method in store, f"Missing method: {method}"


# ── Pairing code generation ───────────────────────────────────────────────────

from pyclaw.store.pg.pairing import _gen_code, _CODE_ALPHABET


class TestPairingCode:
    def test_code_length(self):
        for _ in range(20):
            code = _gen_code()
            assert len(code) == 8

    def test_code_uses_alphabet(self):
        for _ in range(50):
            code = _gen_code()
            for ch in code:
                assert ch in _CODE_ALPHABET, f"Invalid char '{ch}' in code '{code}'"

    def test_codes_are_random(self):
        codes = {_gen_code() for _ in range(100)}
        # Should have high uniqueness (birthday paradox: very low collision for 8 chars)
        assert len(codes) > 90


# ── helpers.py build_update_query compatibility ───────────────────────────────

from pyclaw.store.pg.helpers import build_update_query


class TestBuildUpdateQuery:
    def test_simple_update(self):
        sql, values = build_update_query("agents", "id", {"display_name": "Alice"})
        assert "UPDATE agents" in sql
        assert "display_name = $1" in sql
        assert "WHERE id = $" in sql
        assert "Alice" in values

    def test_jsonb_field_cast(self):
        sql, values = build_update_query("agents", "id", {"settings": {"key": "val"}})
        assert "::jsonb" in sql

    def test_no_sql_injection_in_col(self):
        # Column names come from known dict keys, not user input — safe
        sql, values = build_update_query("test_table", "id", {"name": "'; DROP TABLE test; --"})
        # Injection string should be in values list (as a param), not in SQL
        assert any("DROP TABLE" in str(v) for v in values)
        assert "DROP TABLE" not in sql

    def test_returns_where_last(self):
        sql, values = build_update_query("t", "id", {"a": 1, "b": 2})
        # build_update_query adds updated_at: {a, b, updated_at} = 3 values, WHERE = $4
        where_param = f"${len(values) + 1}"
        assert f"WHERE id = {where_param} RETURNING *" in sql

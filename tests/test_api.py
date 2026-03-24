"""HTTP API integration tests using FastAPI TestClient + mock stores.

No real DB required — stores are mocked via dependency override.
"""
from __future__ import annotations

import os
from typing import Any, Optional
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

# Set required env before importing app
os.environ.setdefault("GOCLAW_GATEWAY_TOKEN", "test-token-123")
os.environ.setdefault("GOCLAW_POSTGRES_DSN", "")  # no DB for unit tests


from pyclaw.main import app
from pyclaw.store.models import AgentData, SessionData, SkillData

# ── Mock stores ───────────────────────────────────────────────────────────────

_AGENT = AgentData(
    id=uuid4(),
    agent_key="test-agent",
    display_name="Test Agent",
    owner_id="user-1",
    provider="openrouter",
    model="anthropic/claude-3-5-sonnet",
    context_window=200000,
    max_tool_iterations=20,
    workspace="/workspace/test-agent",
    agent_type="open",
    status="active",
)

_SESSION = SessionData(
    id=uuid4(),
    session_key="sess-abc",
    agent_id=_AGENT.id,
    user_id="user-1",
    input_tokens=100,
    output_tokens=50,
)

_SKILL = SkillData(
    id=uuid4(),
    name="Test Skill",
    slug="test-skill",
    owner_id="user-1",
    visibility="private",
    status="active",
    file_path="/skills/test-skill.md",
)

# ── Mock store implementations ────────────────────────────────────────────────

import pyclaw.db as db_module
import pyclaw.store.pg.agents as agents_pg
import pyclaw.store.pg.sessions as sessions_pg
import pyclaw.store.pg.skills as skills_pg


class MockAgentStore:
    async def list_all(self): return [_AGENT]
    async def list_accessible(self, user_id: str): return [_AGENT]
    async def has_access(self, agent_id: UUID, user_id: str): return True
    async def get_by_id(self, agent_id: UUID): return _AGENT if agent_id == _AGENT.id else None
    async def get_by_key(self, agent_key: str): return _AGENT if agent_key == _AGENT.agent_key else None
    async def create(self, agent: AgentData): return agent
    async def update(self, agent_id: UUID, updates: dict): return _AGENT
    async def delete(self, agent_id: UUID, owner_id: str): return True


class MockSessionStore:
    async def list(self, agent_id=None, user_id=None, limit=50, offset=0):
        return [_SESSION]


class MockSkillStore:
    async def list(self, owner_id: str, visibility=None, limit=50, offset=0):
        return [_SKILL]


# Patch stores at module level (no DB needed)
def _mock_agent_store():
    return MockAgentStore()

def _mock_session_store():
    return MockSessionStore()

def _mock_skill_store():
    return MockSkillStore()


# Monkeypatch PGAgentStore/etc constructors
import pyclaw.routes.agents as agents_route
import pyclaw.routes.sessions as sessions_route
import pyclaw.routes.skills as skills_route
from pyclaw.store.pg.sessions import PGSessionStore as _OrigSessionStore  # noqa
from pyclaw.store.pg.skills import PGSkillStore as _OrigSkillStore  # noqa

# Override _get_store functions
agents_route._get_store = _mock_agent_store  # type: ignore

# Patch SessionStore + SkillStore inline
_orig_session_init = sessions_pg.PGSessionStore.__init__
_orig_skill_init = skills_pg.PGSkillStore.__init__


# ── Test fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    """TestClient with mock stores and auth token."""
    monkeypatch.setattr(agents_route, "_get_store", _mock_agent_store)

    # Patch db.get() to return None (mock stores don't use pool)
    monkeypatch.setattr(db_module, "get", lambda: None)

    # Patch session/skill stores in the routes module (where they're imported)
    class _PatchedSessionStore(MockSessionStore):
        def __init__(self, pool): pass

    class _PatchedSkillStore(MockSkillStore):
        def __init__(self, pool): pass

    monkeypatch.setattr(sessions_route, "PGSessionStore", _PatchedSessionStore)
    monkeypatch.setattr(skills_route, "PGSkillStore", _PatchedSkillStore)

    return TestClient(app)


_HEADERS = {
    "Authorization": "Bearer test-token-123",
    "X-GoClaw-User-Id": "user-1",
}

# ── Tests ─────────────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_agents(client):
    r = client.get("/v1/agents", headers=_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert "agents" in data
    assert len(data["agents"]) == 1
    assert data["agents"][0]["agent_key"] == "test-agent"


def test_list_agents_no_user_id(client):
    r = client.get("/v1/agents", headers={"Authorization": "Bearer test-token-123"})
    assert r.status_code == 400


def test_list_agents_unauthorized(client):
    r = client.get("/v1/agents")
    assert r.status_code == 401


def test_get_agent_by_id(client):
    r = client.get(f"/v1/agents/{_AGENT.id}", headers=_HEADERS)
    assert r.status_code == 200
    assert r.json()["agent"]["agent_key"] == "test-agent"


def test_get_agent_by_key(client):
    r = client.get("/v1/agents/test-agent", headers=_HEADERS)
    assert r.status_code == 200


def test_get_agent_not_found(client):
    r = client.get(f"/v1/agents/{uuid4()}", headers=_HEADERS)
    assert r.status_code == 404


def test_create_agent(client):
    payload = {
        "agent_key": "new-agent",
        "display_name": "New Agent",
        "provider": "openrouter",
        "model": "anthropic/claude-3-5-sonnet",
    }
    r = client.post("/v1/agents", json=payload, headers=_HEADERS)
    assert r.status_code == 201


def test_create_agent_invalid_slug(client):
    r = client.post("/v1/agents",
                    json={"agent_key": "Invalid Key!"},
                    headers=_HEADERS)
    assert r.status_code == 400


def test_delete_agent(client):
    r = client.delete(f"/v1/agents/{_AGENT.id}", headers=_HEADERS)
    assert r.status_code == 204


def test_list_sessions(client):
    r = client.get("/v1/sessions", headers=_HEADERS)
    assert r.status_code == 200
    assert "sessions" in r.json()


def test_list_skills(client):
    r = client.get("/v1/skills", headers=_HEADERS)
    assert r.status_code == 200
    assert "skills" in r.json()


def test_chat_completions_requires_messages(client):
    """Empty messages returns 400."""
    r = client.post("/v1/chat/completions",
                    json={"model": "goclaw:test-agent", "messages": []},
                    headers=_HEADERS)
    assert r.status_code == 400


def test_chat_completions_requires_user_message(client):
    """System-only messages (no user) returns 400."""
    r = client.post("/v1/chat/completions",
                    json={"model": "goclaw:test-agent",
                          "messages": [{"role": "system", "content": "hi"}]},
                    headers=_HEADERS)
    assert r.status_code == 400

"""Store factory — mirrors Go internal/store/pg/factory.go.

Creates all store instances backed by a shared asyncpg pool.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import asyncpg


@dataclass
class StoreConfig:
    """Config for store factory creation."""
    postgres_dsn: str = ""
    encryption_key: str = ""
    skills_storage_dir: str = ""


@dataclass
class Stores:
    """Top-level container for all storage backends.

    Mirrors Go internal/store/stores.go Stores struct.
    """
    pool: asyncpg.Pool = field(default=None)  # type: ignore[assignment]

    # Core
    sessions: object = None
    memory: object = None
    cron: object = None
    pairing: object = None
    skills: object = None
    agents: object = None
    providers: object = None
    tracing: object = None

    # Extended
    mcp: object = None
    channel_instances: object = None
    config_secrets: object = None
    agent_links: object = None
    teams: object = None
    builtin_tools: object = None
    pending_messages: object = None
    knowledge_graph: object = None
    contacts: object = None
    activity: object = None
    snapshots: object = None
    secure_cli: object = None
    api_keys: object = None
    heartbeats: object = None
    config_permissions: object = None
    tenants: object = None
    tenant_configs: object = None
    memory_admin: object = None
    agent_batches: object = None


async def new_pg_stores(pool: asyncpg.Pool, encryption_key: str = "", skills_dir: str = "") -> Stores:
    """Create all pg-backed stores from a shared pool.

    Mirrors Go pg.NewPGStores().
    """
    from pyclaw.store.pg.sessions import PGSessionStore
    from pyclaw.store.pg.memory import PGMemoryStore
    from pyclaw.store.pg.cron import PGCronStore
    from pyclaw.store.pg.pairing import PGPairingStore
    from pyclaw.store.pg.skills import PGSkillStore
    from pyclaw.store.pg.agents import PGAgentStore
    from pyclaw.store.pg.providers import PGLLMProviderStore
    from pyclaw.store.pg.tracing import PGTraceStore
    from pyclaw.store.pg.mcp_servers import PGMCPServerStore
    from pyclaw.store.pg.channel_instances import PGChannelInstanceStore
    from pyclaw.store.pg.config_secrets import PGConfigSecretsStore
    from pyclaw.store.pg.agent_links import PGAgentLinkStore
    from pyclaw.store.pg.teams import PGTeamStore
    from pyclaw.store.pg.builtin_tools import PGBuiltinToolStore
    from pyclaw.store.pg.pending_messages import PGPendingMessageStore
    from pyclaw.store.pg.knowledge_graph_full import PGKnowledgeGraphStore
    from pyclaw.store.pg.contacts import PGContactStore
    from pyclaw.store.pg.activity import PGActivityStore
    from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
    from pyclaw.store.pg.secure_cli import PGSecureCLIStore
    from pyclaw.store.pg.api_keys import PGAPIKeyStore
    from pyclaw.store.pg.heartbeat import PGHeartbeatStore
    from pyclaw.store.pg.config_permissions import PGConfigPermissionStore
    from pyclaw.store.pg.tenants import PGTenantStore
    from pyclaw.store.pg.tenant_configs import PGTenantConfigStore
    from pyclaw.store.pg.memory_admin import PGMemoryAdminStore
    from pyclaw.store.pg.agents_batch import PGAgentBatchStore

    return Stores(
        pool=pool,
        sessions=PGSessionStore(pool),
        memory=PGMemoryStore(pool),
        cron=PGCronStore(pool),
        pairing=PGPairingStore(pool),
        skills=PGSkillStore(pool),
        agents=PGAgentStore(pool),
        providers=PGLLMProviderStore(pool, encryption_key),
        tracing=PGTraceStore(pool),
        mcp=PGMCPServerStore(pool, encryption_key),
        channel_instances=PGChannelInstanceStore(pool, encryption_key),
        config_secrets=PGConfigSecretsStore(pool, encryption_key),
        agent_links=PGAgentLinkStore(pool),
        teams=PGTeamStore(pool),
        builtin_tools=PGBuiltinToolStore(pool),
        pending_messages=PGPendingMessageStore(pool),
        knowledge_graph=PGKnowledgeGraphStore(pool),
        contacts=PGContactStore(pool),
        activity=PGActivityStore(pool),
        snapshots=PGUsageSnapshotStore(pool),
        secure_cli=PGSecureCLIStore(pool),
        api_keys=PGAPIKeyStore(pool),
        heartbeats=PGHeartbeatStore(pool),
        config_permissions=PGConfigPermissionStore(pool),
        tenants=PGTenantStore(pool),
        tenant_configs=PGTenantConfigStore(pool),
        memory_admin=PGMemoryAdminStore(pool),
        agent_batches=PGAgentBatchStore(pool),
    )


# ── Module-level singleton ────────────────────────────────────────────────────

_stores: Optional[Stores] = None


def set_stores(s: Stores) -> None:
    global _stores
    _stores = s


def get_stores() -> Stores:
    if _stores is None:
        raise RuntimeError("Stores not initialized — call set_stores() first")
    return _stores

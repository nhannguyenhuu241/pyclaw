"""Agent seeder — ensure default agent exists on first run.

Mirrors Go's internal/bootstrap/seed.go.
Creates a default agent with the configured provider/model if none exists.
"""
from __future__ import annotations

import uuid
from typing import Any

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.bootstrap.seeder")

DEFAULT_AGENT_KEY = "default"
DEFAULT_AGENT_NAME = "Default Agent"


async def seed_default_agent(pool: Any, config: Any) -> bool:
    """Create the default agent if it does not exist.

    Returns True if agent was created, False if already existed.
    """
    from pyclaw.store.pg.agents import PGAgentStore
    store = PGAgentStore(pool)

    existing = await store.get_by_key(DEFAULT_AGENT_KEY)
    if existing:
        logger.debug("bootstrap.default_agent_exists")
        return False

    # Derive defaults from config
    defaults = config.agents.defaults if hasattr(config, "agents") else None
    provider = getattr(defaults, "provider", "") if defaults else ""
    model = getattr(defaults, "model", "") if defaults else ""
    workspace = getattr(defaults, "workspace", "~/.goclaw/workspace") if defaults else "~/.goclaw/workspace"
    max_tokens = getattr(defaults, "max_tokens", 4096) if defaults else 4096
    context_window = getattr(defaults, "context_window", 200000) if defaults else 200000
    max_tool_iterations = getattr(defaults, "max_tool_iterations", 20) if defaults else 20
    restrict = getattr(defaults, "restrict_to_workspace", True) if defaults else True

    from pyclaw.store.models import AgentData
    agent = AgentData(
        id=uuid.uuid4(),
        agent_key=DEFAULT_AGENT_KEY,
        name=DEFAULT_AGENT_NAME,
        owner_id="system",
        agent_type="open",
        provider=provider,
        model=model,
        workspace=workspace,
        restrict_to_workspace=restrict,
        max_tokens=max_tokens,
        context_window=context_window,
        max_tool_iterations=max_tool_iterations,
    )
    try:
        await store.create(agent)
        logger.info("bootstrap.default_agent_created", agent_key=DEFAULT_AGENT_KEY)
        return True
    except Exception as exc:
        logger.error("bootstrap.seed_failed", error=str(exc))
        return False

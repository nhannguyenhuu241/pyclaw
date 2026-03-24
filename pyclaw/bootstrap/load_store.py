"""Bootstrap load from store — loads agent context files from DB on startup."""
from __future__ import annotations
import logging
from uuid import UUID

logger = logging.getLogger("pyclaw.bootstrap.load_store")


async def load_agent_context_files(pool, agent_id: UUID, tenant_id: UUID) -> dict[str, str]:
    """Load agent context files from DB into a dict {filename: content}."""
    if not pool:
        return {}
    try:
        rows = await pool.fetch(
            "SELECT file_name, content FROM agent_context_files WHERE agent_id=$1 AND tenant_id=$2",
            agent_id, tenant_id,
        )
        return {row["file_name"]: row["content"] for row in rows}
    except Exception as exc:
        logger.debug("load_agent_context_files: %s", exc)
        return {}


async def load_user_context_files(pool, agent_id: UUID, user_id: str, tenant_id: UUID) -> dict[str, str]:
    """Load user context files from DB."""
    if not pool:
        return {}
    try:
        rows = await pool.fetch(
            "SELECT file_name, content FROM user_context_files "
            "WHERE agent_id=$1 AND user_id=$2 AND tenant_id=$3",
            agent_id, user_id, tenant_id,
        )
        return {row["file_name"]: row["content"] for row in rows}
    except Exception as exc:
        logger.debug("load_user_context_files: %s", exc)
        return {}


__all__ = ["load_agent_context_files", "load_user_context_files"]

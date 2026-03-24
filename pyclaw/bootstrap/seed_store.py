"""Bootstrap seed store — saves generated bootstrap files to DB."""
from __future__ import annotations
import logging
import uuid
from uuid import UUID

logger = logging.getLogger("pyclaw.bootstrap.seed_store")


async def save_agent_context_file(
    pool, agent_id: UUID, tenant_id: UUID, file_name: str, content: str
) -> None:
    """Save an agent context file to the database."""
    if not pool:
        return
    try:
        await pool.execute(
            """
            INSERT INTO agent_context_files (id, agent_id, file_name, content, updated_at, tenant_id)
            VALUES ($1, $2, $3, $4, NOW(), $5)
            ON CONFLICT (agent_id, file_name) DO UPDATE
              SET content = EXCLUDED.content, updated_at = EXCLUDED.updated_at
            """,
            str(uuid.uuid4()), agent_id, file_name, content, tenant_id,
        )
    except Exception as exc:
        logger.error("save_agent_context_file: %s", exc)


__all__ = ["save_agent_context_file"]

"""MCP user credentials store — per-user credentials for MCP servers.

Mirrors Go internal/store/pg/mcp_user_credentials.go.
Table: mcp_user_credentials
"""
from __future__ import annotations

import json
from typing import Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.mcp_user_credentials")

_UPSERT = """
INSERT INTO mcp_user_credentials (server_id, user_id, tenant_id, credentials)
VALUES ($1, $2, $3, $4::jsonb)
ON CONFLICT (server_id, user_id)
DO UPDATE SET credentials = EXCLUDED.credentials,
              updated_at  = NOW()
"""

_SELECT = """
SELECT credentials
FROM mcp_user_credentials
WHERE server_id = $1 AND user_id = $2 AND tenant_id = $3
"""

_DELETE = """
DELETE FROM mcp_user_credentials
WHERE server_id = $1 AND user_id = $2 AND tenant_id = $3
"""


class MCPUserCredentialsMixin:
    """Mix into a PG store class that has self._pool (asyncpg.Pool).

    Provides CRUD for per-user MCP server credentials.
    Credentials are stored as JSONB; encryption is the caller's responsibility
    (wrap with pyclaw.crypto before passing in if needed).
    """

    async def set_user_credentials(
        self,
        server_id: UUID,
        user_id: str,
        credentials: dict,
        tenant_id: UUID,
    ) -> None:
        """UPSERT user credentials for an MCP server."""
        creds_json = json.dumps(credentials)
        await self._pool.execute(_UPSERT, server_id, user_id, tenant_id, creds_json)
        logger.debug(
            "mcp_user_creds.set",
            server_id=str(server_id),
            user_id=user_id,
            tenant_id=str(tenant_id),
        )

    async def get_user_credentials(
        self,
        server_id: UUID,
        user_id: str,
        tenant_id: UUID,
    ) -> Optional[dict]:
        """Retrieve user credentials for an MCP server, or None if not found."""
        row = await self._pool.fetchrow(_SELECT, server_id, user_id, tenant_id)
        if row is None:
            return None
        raw = row["credentials"]
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except Exception:
                return None
        if isinstance(raw, dict):
            return raw
        return None

    async def delete_user_credentials(
        self,
        server_id: UUID,
        user_id: str,
        tenant_id: UUID,
    ) -> bool:
        """DELETE user credentials. Returns True if a row was removed."""
        status = await self._pool.execute(_DELETE, server_id, user_id, tenant_id)
        # asyncpg returns "DELETE N"
        deleted = status.split()[-1] if status else "0"
        return int(deleted) > 0

"""MCP server access control — agent grants and audit logging."""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.mcp_servers_access")


class MCPAccessMixin:
    """Mixin for MCP server access-control operations."""

    async def check_agent_access(
        self,
        server_id,
        agent_id,
        tenant_id,
    ) -> bool:
        """Check if agent has a grant to access MCP server."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                """
                SELECT 1 FROM mcp_server_grants
                WHERE server_id = $1
                  AND agent_id = $2
                  AND tenant_id = $3
                LIMIT 1
                """,
                str(server_id),
                str(agent_id),
                str(tenant_id),
            )
            return row is not None

    async def list_accessible_servers(
        self,
        agent_id,
        tenant_id,
    ) -> list[dict]:
        """List MCP servers accessible to an agent (via grants)."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT s.id, s.name, s.url, s.transport, s.enabled
                FROM mcp_servers s
                JOIN mcp_server_grants g
                  ON g.server_id = s.id
                WHERE g.agent_id = $1
                  AND s.tenant_id = $2
                  AND g.tenant_id = $2
                  AND s.enabled = TRUE
                ORDER BY s.name
                """,
                str(agent_id),
                str(tenant_id),
            )
            return [dict(r) for r in rows]

    async def list_agent_grants(
        self,
        server_id,
        tenant_id,
    ) -> list[dict]:
        """List all agent grants for a server."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT g.agent_id, g.granted_at, a.name AS agent_name
                FROM mcp_server_grants g
                LEFT JOIN agents a
                  ON a.id = g.agent_id AND a.tenant_id = g.tenant_id
                WHERE g.server_id = $1
                  AND g.tenant_id = $2
                ORDER BY g.granted_at DESC
                """,
                str(server_id),
                str(tenant_id),
            )
            return [dict(r) for r in rows]

    async def log_request(
        self,
        server_id,
        agent_id,
        user_id: str,
        tool_name: str,
        status: str,
        tenant_id,
    ) -> None:
        """Log MCP tool call for audit."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            await conn.execute(
                """
                INSERT INTO mcp_request_logs
                    (server_id, agent_id, user_id, tool_name, status, tenant_id, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, NOW())
                """,
                str(server_id),
                str(agent_id),
                user_id,
                tool_name,
                status,
                str(tenant_id),
            )

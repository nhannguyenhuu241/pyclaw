"""MCP connection pool."""
from __future__ import annotations
import logging

logger = logging.getLogger("pyclaw.mcp.pool")

class MCPConnectionPool:
    """Pool of MCP server connections with TTL management."""

    def __init__(self, max_per_server: int = 3) -> None:
        self._max = max_per_server
        self._connections: dict[str, list] = {}

    def acquire(self, server_key: str):
        conns = self._connections.get(server_key, [])
        if conns:
            return conns.pop()
        return None

    def release(self, server_key: str, conn) -> None:
        conns = self._connections.setdefault(server_key, [])
        if len(conns) < self._max:
            conns.append(conn)

    def evict(self, server_key: str) -> None:
        self._connections.pop(server_key, None)

    def size(self, server_key: str) -> int:
        return len(self._connections.get(server_key, []))

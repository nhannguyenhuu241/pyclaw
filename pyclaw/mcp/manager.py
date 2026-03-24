"""MCP manager — manages MCP server connections."""
from __future__ import annotations
import asyncio
import logging
from typing import Optional

logger = logging.getLogger("pyclaw.mcp.manager")

class MCPManager:
    """Manages connections to MCP servers."""

    def __init__(self) -> None:
        self._servers: dict[str, dict] = {}
        self._tools: dict[str, list[dict]] = {}

    def register_server(self, name: str, config: dict) -> None:
        self._servers[name] = config
        logger.info("mcp.server.registered", extra={"name": name})

    def unregister_server(self, name: str) -> None:
        self._servers.pop(name, None)
        self._tools.pop(name, None)

    def cache_server_tools(self, server_name: str, tools: list[dict]) -> None:
        self._tools[server_name] = tools

    def server_tool_names(self, server_name: str) -> list[str]:
        return [t.get("name", "") for t in self._tools.get(server_name, [])]

    def list_servers(self) -> list[str]:
        return list(self._servers.keys())

    def get_server(self, name: str) -> Optional[dict]:
        return self._servers.get(name)

    async def discover_tools(self, server_name: str) -> list[dict]:
        """Discover tools from a registered server."""
        from pyclaw.mcp.bridge import discover_tools
        config = self._servers.get(server_name)
        if not config:
            return []
        try:
            tools = await discover_tools(
                transport=config.get("transport", ""),
                command=config.get("command", ""),
                args=config.get("args", []),
                env=config.get("env", {}),
                url=config.get("url", ""),
                headers=config.get("headers", {}),
            )
            self.cache_server_tools(server_name, tools)
            return tools
        except Exception as exc:
            logger.warning("mcp.discover_failed", extra={"server": server_name, "error": str(exc)})
            return []

"""MCP — Model Context Protocol bridge.

Mirrors Go's internal/mcp/.
Provides stdio + HTTP + SSE MCP server/client bridge.
"""
from pyclaw.mcp.bridge import MCPBridge, MCPTool, MCPToolResult

__all__ = ["MCPBridge", "MCPTool", "MCPToolResult"]

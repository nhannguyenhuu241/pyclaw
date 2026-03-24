"""MCP bridge — connect to MCP servers via stdio or HTTP/SSE.

Mirrors Go's internal/mcp/manager.go + bridge_tool.go.
Supports:
  - stdio: spawn subprocess, communicate via JSON-RPC over stdin/stdout
  - http: POST JSON-RPC to HTTP endpoint
  - sse: Server-Sent Events stream for streaming responses

MCP JSON-RPC protocol version: 2024-11-05
"""
from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.mcp")

MCP_PROTOCOL_VERSION = "2024-11-05"


@dataclass
class MCPTool:
    name: str
    description: str
    input_schema: dict = field(default_factory=dict)
    server: str = ""


@dataclass
class MCPToolResult:
    content: str
    is_error: bool = False


class StdioMCPClient:
    """MCP client over stdio — spawns a subprocess."""

    def __init__(self, command: list[str], env: Optional[dict] = None) -> None:
        self._command = command
        self._env = env
        self._proc: Optional[asyncio.subprocess.Process] = None
        self._pending: dict[str, asyncio.Future] = {}
        self._reader_task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()

    # Secrets that should never be passed to MCP subprocesses
    _SECRET_ENV_KEYS = frozenset({
        "GOCLAW_ENCRYPTION_KEY", "GOCLAW_GATEWAY_TOKEN",
        "GOCLAW_POSTGRES_DSN", "GOCLAW_REDIS_DSN",
    })

    async def start(self) -> None:
        import os
        # Strip gateway secrets from subprocess env to prevent leakage
        base_env = {k: v for k, v in os.environ.items() if k not in self._SECRET_ENV_KEYS}
        proc_env = {**base_env, **(self._env or {})}
        self._proc = await asyncio.create_subprocess_exec(
            *self._command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=proc_env,
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        # Initialize MCP session
        await self._send_request("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "pyclaw", "version": "0.5.0"},
        })

    async def stop(self) -> None:
        if self._reader_task and not self._reader_task.done():
            self._reader_task.cancel()
        if self._proc and self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self._proc.kill()

    async def list_tools(self) -> list[MCPTool]:
        try:
            result = await self._send_request("tools/list", {})
            tools_data = result.get("tools", []) if isinstance(result, dict) else []
            return [
                MCPTool(
                    name=t["name"],
                    description=t.get("description", ""),
                    input_schema=t.get("inputSchema", {}),
                )
                for t in tools_data
            ]
        except Exception as exc:
            logger.warning("mcp.list_tools_failed", error=str(exc))
            return []

    async def call_tool(self, name: str, arguments: dict) -> MCPToolResult:
        try:
            result = await self._send_request("tools/call", {
                "name": name,
                "arguments": arguments,
            })
            content = result.get("content", []) if isinstance(result, dict) else []
            text_parts = [
                c.get("text", "") for c in content
                if isinstance(c, dict) and c.get("type") == "text"
            ]
            is_error = result.get("isError", False) if isinstance(result, dict) else True
            return MCPToolResult(content="\n".join(text_parts), is_error=is_error)
        except Exception as exc:
            return MCPToolResult(content=str(exc), is_error=True)

    async def _send_request(self, method: str, params: dict, timeout: float = 30.0) -> Any:
        if not self._proc or self._proc.returncode is not None:
            raise RuntimeError("MCP subprocess not running")

        req_id = str(uuid.uuid4())
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params,
        }) + "\n"

        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[req_id] = fut

        self._proc.stdin.write(payload.encode())
        await self._proc.stdin.drain()

        try:
            response = await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(req_id, None)

        if "error" in response:
            raise RuntimeError(f"MCP error: {response['error']}")
        return response.get("result")

    async def _read_loop(self) -> None:
        while self._proc and self._proc.stdout:
            try:
                line = await self._proc.stdout.readline()
                if not line:
                    break
                data = json.loads(line.decode())
                req_id = data.get("id")
                if req_id and req_id in self._pending:
                    fut = self._pending[req_id]
                    if not fut.done():
                        fut.set_result(data)
            except asyncio.CancelledError:
                break
            except json.JSONDecodeError as exc:
                logger.debug("mcp.read_bad_json", error=str(exc))
            except Exception as exc:
                logger.warning("mcp.read_loop_error", error=str(exc))
                # Fail all pending futures so callers see TimeoutError → real cause
                for fut in self._pending.values():
                    if not fut.done():
                        fut.set_exception(RuntimeError(f"MCP read loop error: {exc}"))
                break


class HttpMCPClient:
    """MCP client over HTTP (POST JSON-RPC)."""

    def __init__(self, base_url: str, headers: Optional[dict] = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = headers or {}

    async def list_tools(self) -> list[MCPTool]:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/mcp",
                json={"jsonrpc": "2.0", "id": "1", "method": "tools/list", "params": {}},
                headers=self._headers,
                timeout=15.0,
            )
            resp.raise_for_status()
            result = resp.json().get("result", {})
            return [
                MCPTool(name=t["name"], description=t.get("description", ""),
                        input_schema=t.get("inputSchema", {}))
                for t in result.get("tools", [])
            ]

    async def call_tool(self, name: str, arguments: dict) -> MCPToolResult:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/mcp",
                json={"jsonrpc": "2.0", "id": "1", "method": "tools/call",
                      "params": {"name": name, "arguments": arguments}},
                headers=self._headers,
                timeout=30.0,
            )
            resp.raise_for_status()
            result = resp.json().get("result", {})
            content = result.get("content", [])
            text = "\n".join(c.get("text", "") for c in content if c.get("type") == "text")
            return MCPToolResult(content=text, is_error=result.get("isError", False))


# ── MCP Bridge (aggregates multiple servers) ─────────────────────────────────

class MCPBridge:
    """Aggregates tools from multiple MCP servers."""

    def __init__(self) -> None:
        self._clients: dict[str, StdioMCPClient | HttpMCPClient] = {}
        self._tools: dict[str, tuple[str, MCPTool]] = {}  # tool_name → (server, tool)

    def add_stdio(self, name: str, command: list[str], env: Optional[dict] = None) -> None:
        self._clients[name] = StdioMCPClient(command, env)

    def add_http(self, name: str, url: str, headers: Optional[dict] = None) -> None:
        self._clients[name] = HttpMCPClient(url, headers)

    async def start_all(self) -> None:
        for name, client in self._clients.items():
            if isinstance(client, StdioMCPClient):
                try:
                    await client.start()
                    tools = await client.list_tools()
                    for t in tools:
                        t.server = name
                        self._tools[t.name] = (name, t)
                    logger.info("mcp.server_started", name=name, tools=len(tools))
                except Exception as exc:
                    logger.error("mcp.start_failed", name=name, error=str(exc))
            else:
                try:
                    tools = await client.list_tools()
                    for t in tools:
                        t.server = name
                        self._tools[t.name] = (name, t)
                    logger.info("mcp.http_registered", name=name, tools=len(tools))
                except Exception as exc:
                    logger.warning("mcp.http_tools_failed", name=name, error=str(exc))

    async def stop_all(self) -> None:
        for client in self._clients.values():
            if isinstance(client, StdioMCPClient):
                await client.stop()

    async def call_tool(self, name: str, arguments: dict) -> MCPToolResult:
        entry = self._tools.get(name)
        if not entry:
            return MCPToolResult(content=f"MCP tool '{name}' not found", is_error=True)
        server_name, _ = entry
        client = self._clients[server_name]
        return await client.call_tool(name, arguments)

    def available_tools(self) -> list[MCPTool]:
        return [t for _, t in self._tools.values()]


class MCPSSEServer:
    """SSE transport for MCP — allows browser clients to connect.

    Mirrors Go's internal/mcp/bridge_server.go.

    GET  /mcp/sse      — Client connects, receives session_id + tool list as SSE
    POST /mcp/message  — Client sends tool invocations, receives results via SSE
    """

    def __init__(self, bridge: MCPBridge) -> None:
        self._bridge = bridge
        self._sessions: dict[str, asyncio.Queue] = {}  # session_id → event queue
        self._lock = asyncio.Lock()

    async def connect(self, session_id: str) -> asyncio.Queue:
        """Register a new SSE session. Returns queue to drain for events."""
        async with self._lock:
            q: asyncio.Queue = asyncio.Queue(maxsize=100)
            self._sessions[session_id] = q
        # Send initial event with tool list
        tools = self._bridge.available_tools()
        tools_data = [{"name": t.name, "description": t.description} for t in tools]
        import json as _json
        await q.put({"event": "endpoint", "data": _json.dumps({
            "session_id": session_id,
            "tools": tools_data,
            "post_url": "/mcp/message",
        })})
        return q

    async def disconnect(self, session_id: str) -> None:
        async with self._lock:
            self._sessions.pop(session_id, None)

    async def handle_message(self, session_id: str, body: dict) -> dict:
        """Handle incoming MCP message (tool call). Returns response dict."""
        import json as _json
        q = self._sessions.get(session_id)
        if not q:
            return {"error": "session not found"}

        method = body.get("method", "")
        if method == "tools/call":
            params = body.get("params", {})
            tool_name = params.get("name", "")
            arguments = params.get("arguments", {})
            result = await self._bridge.call_tool(tool_name, arguments)
            response = {
                "jsonrpc": "2.0",
                "id": body.get("id"),
                "result": {
                    "content": [{"type": "text", "text": result.content}],
                    "isError": result.is_error,
                },
            }
            # Push result to SSE stream
            try:
                q.put_nowait({"event": "message", "data": _json.dumps(response)})
            except asyncio.QueueFull:
                pass
            return response

        elif method == "tools/list":
            tools = self._bridge.available_tools()
            return {
                "jsonrpc": "2.0",
                "id": body.get("id"),
                "result": {
                    "tools": [{"name": t.name, "description": t.description,
                                "inputSchema": t.input_schema} for t in tools],
                },
            }

        return {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32601, "message": "Method not found"}}


# Singleton SSE server
_sse_server: Optional[MCPSSEServer] = None


def get_sse_server() -> Optional[MCPSSEServer]:
    return _sse_server


def init_sse_server(bridge: MCPBridge) -> MCPSSEServer:
    global _sse_server
    _sse_server = MCPSSEServer(bridge)
    return _sse_server


async def discover_tools(
    transport: str = "",
    command: str = "",
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
    url: str = "",
    headers: dict[str, str] | None = None,
) -> list[dict]:
    """Discover tools from an MCP server.

    Returns a list of tool dicts with 'name', 'description', 'inputSchema'.
    """
    if transport in ("http", "sse") and url:
        client = HttpMCPClient(url, headers=headers or {})
        tools = await client.list_tools()
    elif command:
        client = StdioMCPClient(command, args or [], env or {})
        tools = await client.list_tools()
    else:
        return []
    return [
        {
            "name": t.name,
            "description": t.description,
            "inputSchema": t.input_schema,
        }
        for t in tools
    ]

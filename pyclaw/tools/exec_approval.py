"""Exec approval tool — request human approval for sensitive commands.

Mirrors Go's internal/tools/exec_approval.go.
When enabled, sensitive exec commands pause and wait for user approval
before executing. The WS method exec.approve/deny resolves the pending request.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from pyclaw.tools.registry import ToolResult
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.exec_approval")

_APPROVAL_TIMEOUT = 300.0   # 5 minutes
_APPROVAL_STORE: dict[str, asyncio.Future] = {}  # request_id → future


def register_pending(request_id: str) -> asyncio.Future:
    """Register a pending approval request. Returns future resolved by approve/deny."""
    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _APPROVAL_STORE[request_id] = fut
    return fut


def resolve(request_id: str, approved: bool, note: str = "") -> bool:
    """Resolve a pending approval request. Returns True if found."""
    fut = _APPROVAL_STORE.pop(request_id, None)
    if fut and not fut.done():
        fut.set_result((approved, note))
        return True
    return False


def list_pending() -> list[dict]:
    """List all pending approval requests."""
    return [{"request_id": rid} for rid in _APPROVAL_STORE]


class ExecApprovalTool:
    """Request human approval before executing a potentially dangerous command.

    When approval is configured, this tool blocks execution and emits an event
    for the user to approve or deny via WS method exec.approve / exec.deny.
    """

    def __init__(self, require_approval: bool = True, timeout: float = _APPROVAL_TIMEOUT) -> None:
        self._require_approval = require_approval
        self._timeout = timeout

    def tool_name(self) -> str:
        return "exec_with_approval"

    def tool_description(self) -> str:
        return (
            "Execute a shell command that requires human approval first. "
            "Pauses until user approves or denies the request. "
            "Use for sensitive operations like deployments, deletions, or production changes."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["command", "reason"],
            "properties": {
                "command": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Command as array of strings",
                },
                "reason": {
                    "type": "string",
                    "description": "Explanation of why this command needs to be run",
                },
                "risk_level": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Risk assessment of this command",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        command = arguments.get("command") or []
        reason = str(arguments.get("reason") or "")
        risk_level = str(arguments.get("risk_level") or "medium")

        if not command:
            return ToolResult.error("command is required")
        if not reason:
            return ToolResult.error("reason is required — explain why this command is needed")

        if not self._require_approval:
            # Execute directly
            return await self._execute_command(command)

        # Create approval request
        request_id = str(uuid.uuid4())
        cmd_str = " ".join(str(c) for c in command)

        # Emit approval event via event bus
        from pyclaw.ws.bus import get_bus, Event
        bus = get_bus()
        if bus:
            bus.publish(Event(
                name="exec.approval_required",
                payload={
                    "request_id": request_id,
                    "command": cmd_str,
                    "reason": reason,
                    "risk_level": risk_level,
                    "agent_id": str(context.get("agent_id", "")),
                    "user_id": str(context.get("user_id", "")),
                },
                user_id=str(context.get("user_id", "")),
            ))

        logger.info("exec_approval.pending", request_id=request_id, cmd=cmd_str[:100])
        fut = register_pending(request_id)

        try:
            approved, note = await asyncio.wait_for(fut, timeout=self._timeout)
        except asyncio.TimeoutError:
            _APPROVAL_STORE.pop(request_id, None)
            return ToolResult.error(
                f"Approval request timed out after {int(self._timeout)}s. "
                "The command was NOT executed."
            )

        if not approved:
            return ToolResult.error(
                f"Execution denied by user. {('Reason: ' + note) if note else ''}"
            )

        logger.info("exec_approval.approved", request_id=request_id)
        return await self._execute_command(command)

    async def _execute_command(self, command: list) -> ToolResult:
        """Actually execute the command after approval."""
        try:
            proc = await asyncio.create_subprocess_exec(
                *[str(c) for c in command],
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120.0)
            out = stdout.decode("utf-8", errors="replace").strip()
            err = stderr.decode("utf-8", errors="replace").strip()
            if proc.returncode != 0:
                return ToolResult.error(f"Command failed (exit {proc.returncode}):\n{err or out}")
            return ToolResult.ok(out or "(command completed with no output)")
        except asyncio.TimeoutError:
            return ToolResult.error("Command timed out after 120s")
        except Exception as exc:
            return ToolResult.error(f"Execution failed: {exc}")

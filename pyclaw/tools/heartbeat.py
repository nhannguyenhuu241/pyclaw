"""Heartbeat tool — no-op stub for keep-alive."""
from __future__ import annotations
from typing import Any

class HeartbeatTool:
    @property
    def name(self) -> str: return "heartbeat"
    @property
    def description(self) -> str: return "Send heartbeat to keep session alive."
    def parameters(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}
    async def execute(self, args: dict[str, Any]) -> str:
        return "ok"

__all__ = ["HeartbeatTool"]

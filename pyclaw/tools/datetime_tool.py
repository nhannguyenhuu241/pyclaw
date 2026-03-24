"""Datetime tool — current time, timezone conversion.

Mirrors Go's internal/tools/datetime.go.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pyclaw.tools.registry import ToolResult


class DatetimeTool:
    def tool_name(self) -> str:
        return "datetime"

    def tool_description(self) -> str:
        return "Get current date/time or convert between timezones."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA timezone name (e.g. 'America/New_York', 'Asia/Ho_Chi_Minh'). Defaults to UTC.",
                },
                "format": {
                    "type": "string",
                    "description": "strftime format string. Defaults to ISO 8601.",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        tz_name = str(arguments.get("timezone") or "UTC")
        fmt = str(arguments.get("format") or "")
        try:
            import zoneinfo
            tz = zoneinfo.ZoneInfo(tz_name)
            now = datetime.now(tz)
        except Exception:
            now = datetime.now(timezone.utc)
            tz_name = "UTC"

        if fmt:
            try:
                result = now.strftime(fmt)
            except Exception:
                result = now.isoformat()
        else:
            result = now.isoformat()

        return ToolResult.ok(
            f"Current time in {tz_name}: {result}\n"
            f"UTC: {datetime.now(timezone.utc).isoformat()}"
        )

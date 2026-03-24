"""MCP helper utilities."""
from __future__ import annotations
import json
import re

def sanitize_tool_name(name: str, prefix: str = "") -> str:
    """Sanitize MCP tool name with optional prefix."""
    clean = re.sub(r"[^a-zA-Z0-9_-]", "_", name)
    if prefix:
        return f"{prefix}_{clean}"
    return clean

def parse_tool_input_schema(schema: dict) -> dict:
    """Normalize MCP tool input schema to OpenAI function parameter format."""
    return {
        "type": "object",
        "properties": schema.get("properties", {}),
        "required": schema.get("required", []),
    }

def format_tool_result(result) -> str:
    """Format MCP tool result as string."""
    if isinstance(result, str):
        return result
    if isinstance(result, (dict, list)):
        return json.dumps(result, ensure_ascii=False)
    return str(result)

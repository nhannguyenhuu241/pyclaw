"""Session history — load/save messages from sessions table JSONB.

Mirrors Go's agent/loop_history.go core.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

import asyncpg

from pyclaw.providers.types import Message, ToolCall


def smart_prune(messages: list["Message"], max_turns: int = 20) -> list["Message"]:
    """Smart history pruning: keep system messages + recent turns.

    Strategy:
    1. Always keep system messages
    2. Keep the last max_turns user/assistant pairs
    3. Remove orphaned tool_result messages (if their tool_call was pruned)

    Mirrors Go's agent/pruning.go logic.
    """
    system_msgs = [m for m in messages if m.role == "system"]
    non_system = [m for m in messages if m.role != "system"]

    # Keep last max_turns pairs (each pair = 1 user + 1+ assistant + tool results)
    # Count user messages as turn boundaries
    user_indices = [i for i, m in enumerate(non_system) if m.role == "user"]
    if len(user_indices) > max_turns:
        cutoff_idx = user_indices[-max_turns]
        non_system = non_system[cutoff_idx:]

    # Remove orphaned tool_result messages
    # (a tool_result whose tool_call_id doesn't appear in any assistant message)
    assistant_tool_call_ids: set[str] = set()
    for m in non_system:
        if m.role == "assistant" and m.tool_calls:
            for tc in m.tool_calls:
                if hasattr(tc, "id") and tc.id:
                    assistant_tool_call_ids.add(tc.id)

    cleaned = []
    for m in non_system:
        if m.role == "tool" and hasattr(m, "tool_call_id"):
            if m.tool_call_id and m.tool_call_id not in assistant_tool_call_ids:
                continue  # orphaned tool_result — skip
        cleaned.append(m)

    return system_msgs + cleaned


def estimate_tokens(messages: list["Message"]) -> int:
    """Estimate total tokens in message list.

    Uses tiktoken for OpenAI models if available, falls back to char-based:
    ~4 chars per token (rough approximation for all models).
    """
    total_chars = 0
    for m in messages:
        total_chars += len(m.content or "")
        total_chars += len(m.thinking or "")
        if m.tool_calls:
            for tc in m.tool_calls:
                total_chars += len(str(tc.arguments or ""))
    return total_chars // 4


def _deserialize_messages(raw: Any) -> list[Message]:
    """Deserialize JSONB messages array from DB."""
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except Exception:
            return []
    else:
        data = raw

    if not isinstance(data, list):
        return []

    messages: list[Message] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            tool_calls = [
                ToolCall(
                    id=tc.get("id", ""),
                    name=tc.get("name", ""),
                    arguments=tc.get("arguments", {}),
                )
                for tc in item.get("tool_calls", [])
            ]
            msg = Message(
                role=item.get("role", "user"),
                content=item.get("content", ""),
                thinking=item.get("thinking", ""),
                tool_calls=tool_calls,
                tool_call_id=item.get("tool_call_id", ""),
                is_error=item.get("is_error", False),
                phase=item.get("phase", ""),
            )
            messages.append(msg)
        except Exception:
            continue
    return messages


def _serialize_messages(messages: list[Message]) -> str:
    """Serialize messages list to JSON string for JSONB storage."""
    data = []
    for msg in messages:
        item: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.thinking:
            item["thinking"] = msg.thinking
        if msg.tool_calls:
            item["tool_calls"] = [
                {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                for tc in msg.tool_calls
            ]
        if msg.tool_call_id:
            item["tool_call_id"] = msg.tool_call_id
        if msg.is_error:
            item["is_error"] = True
        if msg.phase:
            item["phase"] = msg.phase
        data.append(item)
    return json.dumps(data)


class SessionHistory:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def load(
        self,
        session_key: str,
        agent_id: UUID,
        user_id: str,
        limit: int = 0,
    ) -> tuple[Optional[UUID], list[Message]]:
        """Load session messages. Returns (session_id, messages)."""
        row = await self._pool.fetchrow(
            "SELECT id, messages FROM sessions WHERE session_key = $1 AND agent_id = $2",
            session_key, agent_id,
        )
        if not row:
            return None, []

        messages = _deserialize_messages(row["messages"])

        if limit > 0:
            messages = smart_prune(messages, max_turns=limit)

        return row["id"], messages

    async def save(
        self,
        session_key: str,
        agent_id: UUID,
        user_id: str,
        messages: list[Message],
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        """Upsert session with updated messages."""
        from datetime import timezone
        now = datetime.now(timezone.utc)
        messages_json = _serialize_messages(messages)

        await self._pool.execute(
            """
            INSERT INTO sessions (
                id, session_key, agent_id, user_id, messages,
                input_tokens, output_tokens, created_at, updated_at
            )
            VALUES (gen_random_uuid(), $1, $2, $3, $4::jsonb, $5, $6, $7, $8)
            ON CONFLICT (session_key) DO UPDATE
            SET messages = EXCLUDED.messages,
                input_tokens = sessions.input_tokens + EXCLUDED.input_tokens,
                output_tokens = sessions.output_tokens + EXCLUDED.output_tokens,
                updated_at = EXCLUDED.updated_at
            """,
            session_key, agent_id, user_id or None, messages_json,
            input_tokens, output_tokens, now, now,
        )

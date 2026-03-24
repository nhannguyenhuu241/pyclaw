"""PostgreSQL PendingMessageStore — channel pending message queue.

Mirrors Go's internal/store/pg/pending_message_store.go.
Table: channel_pending_messages
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import PendingMessageData


def _row_to_msg(row: asyncpg.Record) -> PendingMessageData:
    return PendingMessageData(
        id=row["id"],
        channel_name=row["channel_name"] or "",
        history_key=row["history_key"] or "",
        sender=row["sender"] or "",
        sender_id=row["sender_id"] or "",
        body=row["body"] or "",
        platform_msg_id=row["platform_msg_id"] or "",
        is_summary=bool(row["is_summary"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGPendingMessageStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def append_batch(
        self,
        msgs: list[PendingMessageData],
        tenant_id: Optional[UUID] = None,
    ) -> None:
        if not msgs:
            return
        now = datetime.now(timezone.utc)
        records = []
        for m in msgs:
            if not m.id:
                m.id = uuid.uuid4()
            records.append((
                m.id, m.channel_name, m.history_key,
                m.sender, m.sender_id, m.body,
                m.platform_msg_id or "", m.is_summary,
                now, now, tenant_id,
            ))
        await self._pool.executemany(
            """
            INSERT INTO channel_pending_messages
                (id, channel_name, history_key, sender, sender_id, body,
                 platform_msg_id, is_summary, created_at, updated_at, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            records,
        )

    async def list_by_key(
        self, channel_name: str, history_key: str,
        tenant_id: Optional[UUID] = None,
    ) -> list[PendingMessageData]:
        if tenant_id:
            rows = await self._pool.fetch(
                """SELECT id, channel_name, history_key, sender, sender_id, body,
                          platform_msg_id, is_summary, created_at, updated_at
                   FROM channel_pending_messages
                   WHERE channel_name = $1 AND history_key = $2 AND tenant_id = $3
                   ORDER BY created_at ASC""",
                channel_name, history_key, tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                """SELECT id, channel_name, history_key, sender, sender_id, body,
                          platform_msg_id, is_summary, created_at, updated_at
                   FROM channel_pending_messages
                   WHERE channel_name = $1 AND history_key = $2
                   ORDER BY created_at ASC""",
                channel_name, history_key,
            )
        return [_row_to_msg(r) for r in rows]

    async def delete_by_key(
        self, channel_name: str, history_key: str,
        tenant_id: Optional[UUID] = None,
    ) -> None:
        if tenant_id:
            await self._pool.execute(
                """DELETE FROM channel_pending_messages
                   WHERE channel_name = $1 AND history_key = $2 AND tenant_id = $3""",
                channel_name, history_key, tenant_id,
            )
        else:
            await self._pool.execute(
                "DELETE FROM channel_pending_messages WHERE channel_name = $1 AND history_key = $2",
                channel_name, history_key,
            )

    async def compact(
        self,
        delete_ids: list[UUID],
        summary: PendingMessageData,
        tenant_id: Optional[UUID] = None,
    ) -> None:
        if not delete_ids:
            return
        if not summary.id:
            summary.id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        async with self._pool.acquire() as conn:
            async with conn.transaction():
                placeholders = ", ".join(f"${i+1}" for i in range(len(delete_ids)))
                result = await conn.execute(
                    f"DELETE FROM channel_pending_messages WHERE id IN ({placeholders})",
                    *delete_ids,
                )
                if result == "DELETE 0":
                    return  # already compacted

                await conn.execute(
                    """
                    INSERT INTO channel_pending_messages
                        (id, channel_name, history_key, sender, sender_id, body,
                         platform_msg_id, is_summary, created_at, updated_at, tenant_id)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                    """,
                    summary.id, summary.channel_name, summary.history_key,
                    summary.sender, summary.sender_id, summary.body,
                    summary.platform_msg_id or "", True, now, now, tenant_id,
                )

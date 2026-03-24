"""PostgreSQL ContactStore — channel contact upsert/lookup.

Mirrors Go's internal/store/pg/channel_contacts.go.
Table: channel_contacts
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import ContactData


def _row_to_contact(row: asyncpg.Record) -> ContactData:
    meta = row["metadata"]
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = None
    return ContactData(
        id=row["id"],
        sender_id=row["sender_id"] or "",
        channel_type=row["channel_type"] or "",
        username=row["username"] or "",
        display_name=row["display_name"] or "",
        metadata=meta,
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGContactStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def upsert(self, contact: ContactData) -> ContactData:
        if not contact.id:
            contact.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        meta_json = json.dumps(contact.metadata or {})
        row = await self._pool.fetchrow(
            """
            INSERT INTO channel_contacts
                (id, sender_id, channel_type, username, display_name, metadata, tenant_id, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9)
            ON CONFLICT (sender_id, channel_type) DO UPDATE SET
                username = COALESCE(EXCLUDED.username, channel_contacts.username),
                display_name = COALESCE(EXCLUDED.display_name, channel_contacts.display_name),
                metadata = EXCLUDED.metadata,
                updated_at = EXCLUDED.updated_at
            RETURNING id, sender_id, channel_type, username, display_name, metadata, tenant_id, created_at, updated_at
            """,
            contact.id, contact.sender_id, contact.channel_type,
            contact.username or None, contact.display_name or None,
            meta_json, contact.tenant_id, now, now,
        )
        return _row_to_contact(row)

    async def get(self, sender_id: str, channel_type: str) -> Optional[ContactData]:
        row = await self._pool.fetchrow(
            """SELECT id, sender_id, channel_type, username, display_name, metadata, tenant_id, created_at, updated_at
               FROM channel_contacts WHERE sender_id = $1 AND channel_type = $2""",
            sender_id, channel_type,
        )
        return _row_to_contact(row) if row else None

    async def list(self, tenant_id: Optional[UUID] = None) -> list[ContactData]:
        if tenant_id:
            rows = await self._pool.fetch(
                """SELECT id, sender_id, channel_type, username, display_name, metadata, tenant_id, created_at, updated_at
                   FROM channel_contacts WHERE tenant_id = $1 ORDER BY display_name""",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                """SELECT id, sender_id, channel_type, username, display_name, metadata, tenant_id, created_at, updated_at
                   FROM channel_contacts ORDER BY display_name""",
            )
        return [_row_to_contact(r) for r in rows]

    async def delete(self, contact_id: UUID) -> bool:
        result = await self._pool.execute(
            "DELETE FROM channel_contacts WHERE id = $1", contact_id,
        )
        return result == "DELETE 1"

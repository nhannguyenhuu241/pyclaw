"""Channel contact/sender info — upsert and query channel_contacts."""
from __future__ import annotations

import json
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.channel_contacts")


class ChannelContactsMixin:
    """Mixin for channel contact (sender) operations."""

    async def upsert_contact(
        self,
        channel: str,
        platform_id: str,
        display_name: str,
        tenant_id,
        metadata: dict | None = None,
    ) -> dict:
        """UPSERT into channel_contacts."""
        meta_json = json.dumps(metadata or {})
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                """
                INSERT INTO channel_contacts
                    (channel, platform_id, display_name, tenant_id, metadata, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5::jsonb, NOW(), NOW())
                ON CONFLICT (channel, platform_id, tenant_id) DO UPDATE
                SET display_name = EXCLUDED.display_name,
                    metadata     = EXCLUDED.metadata,
                    updated_at   = NOW()
                RETURNING id, channel, platform_id, display_name, metadata, created_at, updated_at
                """,
                channel,
                platform_id,
                display_name,
                str(tenant_id),
                meta_json,
            )
            return dict(row) if row else {}

    async def get_contact(
        self,
        channel: str,
        platform_id: str,
        tenant_id,
    ) -> Optional[dict]:
        """Get contact by channel + platform_id."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            row = await conn.fetchrow(
                """
                SELECT id, channel, platform_id, display_name, metadata, created_at, updated_at
                FROM channel_contacts
                WHERE channel = $1
                  AND platform_id = $2
                  AND tenant_id = $3
                """,
                channel,
                platform_id,
                str(tenant_id),
            )
            return dict(row) if row else None

    async def list_contacts(
        self,
        channel: str,
        tenant_id,
        limit: int = 100,
    ) -> list[dict]:
        """List contacts for a channel."""
        async with self.pool.acquire() as conn:  # type: ignore[attr-defined]
            rows = await conn.fetch(
                """
                SELECT id, channel, platform_id, display_name, metadata, created_at, updated_at
                FROM channel_contacts
                WHERE channel = $1
                  AND tenant_id = $2
                ORDER BY updated_at DESC
                LIMIT $3
                """,
                channel,
                str(tenant_id),
                limit,
            )
            return [dict(r) for r in rows]

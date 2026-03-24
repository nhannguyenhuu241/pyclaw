"""Activity log store — mixin with tenant-scoped helpers.

Mirrors Go internal/store/pg/activity_store.go (additional convenience methods).
The core PGActivityStore already lives in activity.py; this mixin adds
higher-level wrappers suited for tenant-aware callers.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.activity_store")


class ActivityStoreMixin:
    """Mix into PGActivityStore for additional tenant-scoped methods.

    Expects self._pool to be an asyncpg.Pool instance.
    """

    async def log(
        self,
        tenant_id: UUID,
        actor_id: str,
        action: str,
        resource_type: str = "",
        resource_id: str = "",
        metadata: Optional[dict] = None,
    ) -> None:
        """INSERT a single activity log entry into activity_logs."""
        details_json = json.dumps(metadata or {})
        await self._pool.execute(
            """
            INSERT INTO activity_logs
                (actor_type, actor_id, action, entity_type, entity_id,
                 details, ip_address, tenant_id)
            VALUES ('user', $1, $2, $3, $4, $5::jsonb, '', $6)
            """,
            actor_id,
            action,
            resource_type or "",
            resource_id or "",
            details_json,
            tenant_id,
        )
        logger.debug(
            "activity.logged",
            tenant_id=str(tenant_id),
            actor_id=actor_id,
            action=action,
        )

    async def list_recent(
        self,
        tenant_id: UUID,
        limit: int = 50,
        actor_id: str = "",
    ) -> list[dict]:
        """SELECT recent activity logs, optionally filtered by actor_id."""
        if actor_id:
            rows = await self._pool.fetch(
                """
                SELECT id, actor_type, actor_id, action,
                       COALESCE(entity_type, '') AS entity_type,
                       COALESCE(entity_id, '')   AS entity_id,
                       COALESCE(details, 'null'::jsonb) AS details,
                       COALESCE(ip_address, '')  AS ip_address,
                       created_at
                FROM activity_logs
                WHERE tenant_id = $1 AND actor_id = $2
                ORDER BY created_at DESC
                LIMIT $3
                """,
                tenant_id,
                actor_id,
                limit,
            )
        else:
            rows = await self._pool.fetch(
                """
                SELECT id, actor_type, actor_id, action,
                       COALESCE(entity_type, '') AS entity_type,
                       COALESCE(entity_id, '')   AS entity_id,
                       COALESCE(details, 'null'::jsonb) AS details,
                       COALESCE(ip_address, '')  AS ip_address,
                       created_at
                FROM activity_logs
                WHERE tenant_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                tenant_id,
                limit,
            )
        result = []
        for row in rows:
            d = dict(row)
            raw = d.get("details")
            if isinstance(raw, str):
                try:
                    d["details"] = json.loads(raw)
                except Exception:
                    d["details"] = None
            result.append(d)
        return result

    async def count_by_actor(
        self,
        tenant_id: UUID,
        actor_id: str,
        since_hours: int = 24,
    ) -> int:
        """COUNT activity entries for rate-limiting checks."""
        since = datetime.now(tz=timezone.utc) - timedelta(hours=since_hours)
        row = await self._pool.fetchrow(
            """
            SELECT COUNT(*) AS cnt
            FROM activity_logs
            WHERE tenant_id = $1
              AND actor_id = $2
              AND created_at >= $3
            """,
            tenant_id,
            actor_id,
            since,
        )
        return int(row["cnt"]) if row else 0

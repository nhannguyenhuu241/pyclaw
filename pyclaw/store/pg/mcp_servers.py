"""PostgreSQL MCPServerStore — MCP server CRUD + grants + user credentials.

Mirrors Go's internal/store/pg/mcp_servers.go + mcp_servers_access.go + mcp_user_credentials.go.
Tables: mcp_servers, mcp_server_grants, mcp_user_credentials
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.crypto import decrypt, encrypt, is_encrypted
from pyclaw.store.models import MCPServerData

_SELECT = """
    id, name, display_name, transport, command, url, env, headers,
    enabled, owner_id, tenant_id, created_at, updated_at
"""


def _row_to_server(row: asyncpg.Record) -> MCPServerData:
    def _parse_json(v):
        if v is None:
            return None
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return None
        return v

    return MCPServerData(
        id=row["id"],
        name=row["name"] or "",
        display_name=row["display_name"] or "",
        transport=row["transport"] or "stdio",
        command=_parse_json(row["command"]),
        url=row["url"] or "",
        env=_parse_json(row["env"]),
        headers=_parse_json(row["headers"]),
        enabled=bool(row["enabled"]),
        owner_id=row["owner_id"] or "",
        tenant_id=row["tenant_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PGMCPServerStore:
    def __init__(self, pool: asyncpg.Pool, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    async def create(self, server: MCPServerData) -> MCPServerData:
        if not server.id:
            server.id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            f"""
            INSERT INTO mcp_servers
                (id, name, display_name, transport, command, url, env, headers,
                 enabled, owner_id, tenant_id, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5::jsonb,$6,$7::jsonb,$8::jsonb,$9,$10,$11,$12,$13)
            """,
            server.id, server.name, server.display_name or "",
            server.transport or "stdio",
            json.dumps(server.command) if server.command else None,
            server.url or "",
            json.dumps(server.env) if server.env else None,
            json.dumps(server.headers) if server.headers else None,
            server.enabled, server.owner_id, server.tenant_id, now, now,
        )
        server.created_at = now
        server.updated_at = now
        return server

    async def get(self, server_id: UUID) -> Optional[MCPServerData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM mcp_servers WHERE id = $1", server_id,
        )
        return _row_to_server(row) if row else None

    async def get_by_name(self, name: str) -> Optional[MCPServerData]:
        row = await self._pool.fetchrow(
            f"SELECT {_SELECT} FROM mcp_servers WHERE name = $1", name,
        )
        return _row_to_server(row) if row else None

    async def list(self, owner_id: str = "") -> list[MCPServerData]:
        if owner_id:
            rows = await self._pool.fetch(
                f"SELECT {_SELECT} FROM mcp_servers WHERE owner_id = $1 ORDER BY name",
                owner_id,
            )
        else:
            rows = await self._pool.fetch(
                f"SELECT {_SELECT} FROM mcp_servers ORDER BY name",
            )
        return [_row_to_server(r) for r in rows]

    async def update(self, server_id: UUID, updates: dict) -> None:
        from pyclaw.store.pg.helpers import build_update_query
        for field in ("command", "env", "headers"):
            if field in updates and isinstance(updates[field], (dict, list)):
                updates[field] = json.dumps(updates[field])
        updates["updated_at"] = datetime.now(timezone.utc)
        sql, values = build_update_query("mcp_servers", "id", updates)
        values.append(server_id)
        await self._pool.execute(sql, *values)

    async def delete(self, server_id: UUID) -> None:
        await self._pool.execute("DELETE FROM mcp_servers WHERE id = $1", server_id)

    # ── Grants (agent ↔ server access) ────────────────────────────────────────

    async def grant_access(self, server_id: UUID, agent_id: UUID) -> None:
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO mcp_server_grants (id, server_id, agent_id, created_at)
            VALUES ($1,$2,$3,$4)
            ON CONFLICT (server_id, agent_id) DO NOTHING
            """,
            uuid.uuid4(), server_id, agent_id, now,
        )

    async def revoke_access(self, server_id: UUID, agent_id: UUID) -> None:
        await self._pool.execute(
            "DELETE FROM mcp_server_grants WHERE server_id = $1 AND agent_id = $2",
            server_id, agent_id,
        )

    async def list_for_agent(self, agent_id: UUID) -> list[MCPServerData]:
        rows = await self._pool.fetch(
            """SELECT s.id, s.name, s.display_name, s.transport, s.command, s.url,
                      s.env, s.headers, s.enabled, s.owner_id, s.tenant_id,
                      s.created_at, s.updated_at
               FROM mcp_servers s
               JOIN mcp_server_grants g ON g.server_id = s.id
               WHERE g.agent_id = $1 AND s.enabled = true ORDER BY s.name""",
            agent_id,
        )
        return [_row_to_server(r) for r in rows]

    # ── User credentials ──────────────────────────────────────────────────────

    async def set_user_creds(
        self, server_id: UUID, user_id: str, creds: dict
    ) -> None:
        creds_json = json.dumps(creds)
        if self._enc_key:
            creds_json = encrypt(creds_json, self._enc_key)
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            """
            INSERT INTO mcp_user_credentials (id, server_id, user_id, credentials, created_at, updated_at)
            VALUES ($1,$2,$3,$4,$5,$6)
            ON CONFLICT (server_id, user_id) DO UPDATE SET
                credentials = EXCLUDED.credentials, updated_at = EXCLUDED.updated_at
            """,
            uuid.uuid4(), server_id, user_id, creds_json, now, now,
        )

    async def get_user_creds(self, server_id: UUID, user_id: str) -> Optional[dict]:
        row = await self._pool.fetchrow(
            "SELECT credentials FROM mcp_user_credentials WHERE server_id = $1 AND user_id = $2",
            server_id, user_id,
        )
        if not row:
            return None
        raw = row["credentials"] or ""
        if self._enc_key and is_encrypted(raw):
            try:
                raw = decrypt(raw, self._enc_key)
            except Exception:
                return None
        try:
            return json.loads(raw)
        except Exception:
            return None

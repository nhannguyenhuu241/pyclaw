"""PostgreSQL PairingStore — device pairing requests + paired devices.

Mirrors Go's internal/store/pg/pairing.go.
Tables: pairing_requests, paired_devices
"""
from __future__ import annotations

import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

import asyncpg

from pyclaw.store.models import PairedDeviceData, PairingRequestData

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 8
_CODE_TTL = timedelta(minutes=60)
_DEVICE_TTL = timedelta(days=30)
_MAX_PENDING = 3


def _gen_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))


class PGPairingStore:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def request_pairing(
        self,
        sender_id: str,
        channel: str,
        chat_id: str,
        account_id: str,
        tenant_id: Optional[UUID] = None,
        metadata: Optional[dict] = None,
    ) -> str:
        now = datetime.now(timezone.utc)
        # Prune expired
        await self._pool.execute(
            "DELETE FROM pairing_requests WHERE expires_at < $1", now,
        )
        # Check existing
        existing = await self._pool.fetchval(
            "SELECT code FROM pairing_requests WHERE sender_id = $1 AND channel = $2",
            sender_id, channel,
        )
        if existing:
            return existing

        # Check max pending
        count = await self._pool.fetchval(
            "SELECT COUNT(*) FROM pairing_requests WHERE account_id = $1", account_id,
        )
        if (count or 0) >= _MAX_PENDING:
            raise ValueError(f"Max pending pairing requests ({_MAX_PENDING}) exceeded")

        code = _gen_code()
        meta_json = json.dumps(metadata or {})
        await self._pool.execute(
            """
            INSERT INTO pairing_requests
                (id, code, sender_id, channel, chat_id, account_id, expires_at, created_at, metadata, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            """,
            uuid.uuid4(), code, sender_id, channel, chat_id, account_id,
            now + _CODE_TTL, now, meta_json, tenant_id,
        )
        return code

    async def approve_pairing(
        self, code: str, approved_by: str, tenant_id: Optional[UUID] = None,
    ) -> Optional[PairedDeviceData]:
        now = datetime.now(timezone.utc)
        await self._pool.execute(
            "DELETE FROM pairing_requests WHERE expires_at < $1", now,
        )
        row = await self._pool.fetchrow(
            """SELECT id, sender_id, channel, chat_id,
                      COALESCE(metadata,'{}') AS metadata, tenant_id
               FROM pairing_requests WHERE code = $1""",
            code,
        )
        if not row:
            return None
        req_id = row["id"]
        sender_id = row["sender_id"]
        channel = row["channel"]
        chat_id = row["chat_id"]
        meta_str = row["metadata"]
        req_tenant = row["tenant_id"] or tenant_id

        await self._pool.execute("DELETE FROM pairing_requests WHERE id = $1", req_id)

        meta_json = meta_str if isinstance(meta_str, str) else json.dumps(meta_str)
        await self._pool.execute(
            """
            INSERT INTO paired_devices
                (id, sender_id, channel, chat_id, paired_by, paired_at, metadata, expires_at, tenant_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            """,
            uuid.uuid4(), sender_id, channel, chat_id, approved_by,
            now, meta_json, now + _DEVICE_TTL, req_tenant,
        )
        meta = {}
        try:
            meta = json.loads(meta_json)
        except Exception:
            pass
        return PairedDeviceData(
            sender_id=sender_id, channel=channel, chat_id=chat_id,
            paired_by=approved_by, paired_at=now, metadata=meta,
        )

    async def deny_pairing(self, code: str) -> None:
        result = await self._pool.execute(
            "DELETE FROM pairing_requests WHERE code = $1", code,
        )
        if result == "DELETE 0":
            raise ValueError(f"Pairing code {code} not found or expired")

    async def revoke_pairing(self, sender_id: str, channel: str) -> None:
        await self._pool.execute(
            "DELETE FROM paired_devices WHERE sender_id = $1 AND channel = $2",
            sender_id, channel,
        )

    async def is_paired(self, sender_id: str, channel: str) -> bool:
        count = await self._pool.fetchval(
            """SELECT COUNT(*) FROM paired_devices
               WHERE sender_id = $1 AND channel = $2
                 AND (expires_at IS NULL OR expires_at > NOW())""",
            sender_id, channel,
        )
        return (count or 0) > 0

    async def list_pending(self, tenant_id: Optional[UUID] = None) -> list[PairingRequestData]:
        now = datetime.now(timezone.utc)
        await self._pool.execute("DELETE FROM pairing_requests WHERE expires_at < $1", now)
        if tenant_id:
            rows = await self._pool.fetch(
                """SELECT code, sender_id, channel, chat_id, account_id, created_at, expires_at,
                          COALESCE(metadata,'{}') AS metadata
                   FROM pairing_requests WHERE tenant_id = $1 ORDER BY created_at DESC""",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                """SELECT code, sender_id, channel, chat_id, account_id, created_at, expires_at,
                          COALESCE(metadata,'{}') AS metadata
                   FROM pairing_requests ORDER BY created_at DESC""",
            )
        result = []
        for r in rows:
            meta = {}
            try:
                meta = json.loads(r["metadata"])
            except Exception:
                pass
            result.append(PairingRequestData(
                code=r["code"], sender_id=r["sender_id"],
                channel=r["channel"], chat_id=r["chat_id"],
                account_id=r["account_id"],
                expires_at=r["expires_at"], created_at=r["created_at"],
                metadata=meta,
            ))
        return result

    async def list_paired(self, tenant_id: Optional[UUID] = None) -> list[PairedDeviceData]:
        await self._pool.execute(
            "DELETE FROM paired_devices WHERE expires_at IS NOT NULL AND expires_at < NOW()",
        )
        if tenant_id:
            rows = await self._pool.fetch(
                """SELECT sender_id, channel, chat_id, paired_by, paired_at,
                          COALESCE(metadata,'{}') AS metadata
                   FROM paired_devices WHERE tenant_id = $1 ORDER BY paired_at DESC""",
                tenant_id,
            )
        else:
            rows = await self._pool.fetch(
                """SELECT sender_id, channel, chat_id, paired_by, paired_at,
                          COALESCE(metadata,'{}') AS metadata
                   FROM paired_devices ORDER BY paired_at DESC""",
            )
        result = []
        for r in rows:
            meta = {}
            try:
                meta = json.loads(r["metadata"])
            except Exception:
                pass
            result.append(PairedDeviceData(
                sender_id=r["sender_id"], channel=r["channel"],
                chat_id=r["chat_id"], paired_by=r["paired_by"],
                paired_at=r["paired_at"], metadata=meta,
            ))
        return result

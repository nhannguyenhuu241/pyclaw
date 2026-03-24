"""Skill grant operations mixin — mirrors Go internal/store/pg/skills_grants.go."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from uuid import UUID

import asyncpg

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.store.pg.skills_grants")


class SkillGrantsMixin:
    """Mixin that adds agent- and user-level skill grant operations.

    Requires subclass to provide:
        self._pool: asyncpg.Pool
    """

    # ── Agent grants ──────────────────────────────────────────────────────────

    async def grant_to_agent(
        self,
        skill_id: UUID,
        agent_id: UUID,
        version: int,
        granted_by: str,
    ) -> None:
        """Grant a skill (at a specific version) to an agent."""
        now = datetime.now(timezone.utc)
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        await pool.execute(
            """
            INSERT INTO skill_agent_grants (id, skill_id, agent_id, version, granted_by, created_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (skill_id, agent_id) DO UPDATE
                SET version = EXCLUDED.version,
                    granted_by = EXCLUDED.granted_by,
                    created_at = EXCLUDED.created_at
            """,
            uuid.uuid4(), skill_id, agent_id, version, granted_by, now,
        )
        logger.debug(
            "skill granted to agent",
            extra={"skill_id": str(skill_id), "agent_id": str(agent_id)},
        )

    async def revoke_from_agent(
        self,
        skill_id: UUID,
        agent_id: UUID,
        tenant_id: UUID,
    ) -> None:
        """Revoke a skill grant from an agent."""
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        await pool.execute(
            """
            DELETE FROM skill_agent_grants
            WHERE skill_id = $1 AND agent_id = $2
            """,
            skill_id, agent_id,
        )
        logger.debug(
            "skill revoked from agent",
            extra={"skill_id": str(skill_id), "agent_id": str(agent_id)},
        )

    async def list_agent_grants(
        self,
        skill_id: UUID,
        tenant_id: UUID,
    ) -> list[dict]:
        """List all agents that have been granted a skill."""
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        rows = await pool.fetch(
            """
            SELECT agent_id, version, granted_by, created_at
            FROM skill_agent_grants
            WHERE skill_id = $1
            ORDER BY created_at
            """,
            skill_id,
        )
        return [
            {
                "agent_id": r["agent_id"],
                "version": r["version"],
                "granted_by": r["granted_by"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    # ── User grants ───────────────────────────────────────────────────────────

    async def grant_to_user(
        self,
        skill_id: UUID,
        user_id: str,
        version: int,
        granted_by: str,
    ) -> None:
        """Grant a skill (at a specific version) to a user."""
        now = datetime.now(timezone.utc)
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        await pool.execute(
            """
            INSERT INTO skill_user_grants (id, skill_id, user_id, version, granted_by, created_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (skill_id, user_id) DO UPDATE
                SET version = EXCLUDED.version,
                    granted_by = EXCLUDED.granted_by,
                    created_at = EXCLUDED.created_at
            """,
            uuid.uuid4(), skill_id, user_id, version, granted_by, now,
        )
        logger.debug(
            "skill granted to user",
            extra={"skill_id": str(skill_id), "user_id": user_id},
        )

    async def revoke_from_user(
        self,
        skill_id: UUID,
        user_id: str,
        tenant_id: UUID,
    ) -> None:
        """Revoke a skill grant from a user."""
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        await pool.execute(
            """
            DELETE FROM skill_user_grants
            WHERE skill_id = $1 AND user_id = $2
            """,
            skill_id, user_id,
        )
        logger.debug(
            "skill revoked from user",
            extra={"skill_id": str(skill_id), "user_id": user_id},
        )

    async def list_user_grants(
        self,
        skill_id: UUID,
        tenant_id: UUID,
    ) -> list[dict]:
        """List all users that have been granted a skill."""
        pool: asyncpg.Pool = self._pool  # type: ignore[attr-defined]
        rows = await pool.fetch(
            """
            SELECT user_id, version, granted_by, created_at
            FROM skill_user_grants
            WHERE skill_id = $1
            ORDER BY created_at
            """,
            skill_id,
        )
        return [
            {
                "user_id": r["user_id"],
                "version": r["version"],
                "granted_by": r["granted_by"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

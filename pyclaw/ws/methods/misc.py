"""sessions.*, skills.*, cron.*, health WS RPC methods."""
from __future__ import annotations

from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame,
    error_response, ok_response,
)


def make_misc_methods(pool):
    from pyclaw.store.pg.sessions import PGSessionStore
    from pyclaw.store.pg.skills import PGSkillStore
    from pyclaw.store.pg.cron import PGCronStore

    # ── Health ────────────────────────────────────────────────────────────

    async def handle_health(client: WSClient, frame: RequestFrame) -> None:
        await client.send_response(ok_response(frame.id, {"status": "ok", "service": "pyclaw"}))

    # ── sessions.* ────────────────────────────────────────────────────────

    async def handle_sessions_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        limit = int((params.get("limit") or 50) if isinstance(params, dict) else 50)
        sessions = await PGSessionStore(pool).list(user_id=client.user_id, limit=limit)
        await client.send_response(ok_response(frame.id, {
            "sessions": [s.model_dump(mode="json") for s in sessions]
        }))

    async def handle_sessions_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        session_key = (params.get("sessionKey") or params.get("session_key", "")) if isinstance(params, dict) else ""
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        await pool.execute(
            "DELETE FROM sessions WHERE session_key = $1 AND user_id = $2",
            session_key, client.user_id,
        )
        await client.send_response(ok_response(frame.id, {"deleted": True}))

    async def handle_sessions_reset(client: WSClient, frame: RequestFrame) -> None:
        """Clear messages from a session (keep metadata)."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        session_key = (params.get("sessionKey") or params.get("session_key", "")) if isinstance(params, dict) else ""
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        from datetime import datetime, timezone
        await pool.execute(
            "UPDATE sessions SET messages = '[]'::jsonb, updated_at = $1 WHERE session_key = $2 AND user_id = $3",
            datetime.now(timezone.utc), session_key, client.user_id,
        )
        await client.send_response(ok_response(frame.id, {"reset": True}))

    # ── skills.* ─────────────────────────────────────────────────────────

    async def handle_skills_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        skills = await PGSkillStore(pool).list(owner_id=client.user_id)
        await client.send_response(ok_response(frame.id, {
            "skills": [s.model_dump(mode="json") for s in skills]
        }))

    # ── cron.* ───────────────────────────────────────────────────────────

    async def handle_cron_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        import uuid as _uuid
        agent_id_str = (params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = _uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        jobs = await PGCronStore(pool).list(agent_id=agent_id, owner_id=client.user_id)
        await client.send_response(ok_response(frame.id, {"jobs": [
            {"id": str(j.id), "name": j.name, "schedule": j.schedule,
             "enabled": j.enabled, "message": j.message,
             "nextRunAt": j.next_run_at.isoformat() if j.next_run_at else None}
            for j in jobs
        ]}))

    async def handle_cron_toggle(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        import uuid as _uuid
        job_id_str = (params.get("jobId") or params.get("id", "")) if isinstance(params, dict) else ""
        enabled = bool(params.get("enabled", True)) if isinstance(params, dict) else True
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = _uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        updated = await PGCronStore(pool).update(job_id, {"enabled": enabled})
        if not updated:
            await client.send_response(error_response(frame.id, "not_found", "job not found"))
            return
        await client.send_response(ok_response(frame.id, {"enabled": enabled}))

    async def handle_cron_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        import uuid as _uuid
        job_id_str = (params.get("jobId") or params.get("id", "")) if isinstance(params, dict) else ""
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = _uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        deleted = await PGCronStore(pool).delete(job_id)
        await client.send_response(ok_response(frame.id, {"deleted": deleted}))

    return {
        "health":           handle_health,
        "sessions.list":    handle_sessions_list,
        "sessions.delete":  handle_sessions_delete,
        "sessions.reset":   handle_sessions_reset,
        "skills.list":      handle_skills_list,
        "cron.list":        handle_cron_list,
        "cron.toggle":      handle_cron_toggle,
        "cron.delete":      handle_cron_delete,
    }

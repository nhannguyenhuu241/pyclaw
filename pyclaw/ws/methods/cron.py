"""cron.* WS RPC methods — full CRUD.

Mirrors Go's internal/gateway/methods/cron.go.
"""
from __future__ import annotations

import uuid
from typing import Optional

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def _job_dict(j) -> dict:
    return {
        "id": str(j.id),
        "name": j.name,
        "schedule": j.schedule,
        "enabled": j.enabled,
        "message": j.message,
        "channel": j.channel,
        "chatId": j.chat_id,
        "userId": j.user_id,
        "timezone": j.timezone,
        "nextRunAt": j.next_run_at.isoformat() if j.next_run_at else None,
        "lastRunAt": j.last_run_at.isoformat() if j.last_run_at else None,
        "createdAt": j.created_at.isoformat() if j.created_at else None,
    }


def make_cron_methods(pool):
    from pyclaw.store.pg.cron import PGCronStore

    def _store():
        return PGCronStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        jobs = await _store().list(agent_id=agent_id, owner_id=client.user_id)
        await client.send_response(ok_response(frame.id, {"jobs": [_job_dict(j) for j in jobs]}))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        job_id_str = str(params.get("jobId") or params.get("id") or "") if isinstance(params, dict) else ""
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        job = await _store().get(job_id)
        if not job:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "job not found"))
            return
        await client.send_response(ok_response(frame.id, _job_dict(job)))

    async def handle_create(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        schedule = str(params.get("schedule") or "")
        message = str(params.get("message") or "")
        if not agent_id_str or not schedule or not message:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId, schedule, message required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return

        # Compute next run
        from pyclaw.cron.service import _compute_next_run
        tz = str(params.get("timezone") or "")
        next_run = _compute_next_run(schedule, tz or None)

        job = await _store().create(
            agent_id=agent_id,
            owner_id=client.user_id,
            name=str(params.get("name") or ""),
            schedule=schedule,
            message=message,
            channel=str(params.get("channel") or "") or None,
            chat_id=str(params.get("chatId") or "") or None,
            user_id=str(params.get("userId") or "") or None,
            tz=tz or None,
            settings=params.get("settings"),
            next_run_at=next_run,
        )
        await client.send_response(ok_response(frame.id, _job_dict(job)))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        job_id_str = str(params.get("jobId") or params.get("id") or "")
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        updates = {k: v for k, v in params.items() if k not in ("jobId", "id")}
        updated = await _store().update(job_id, updates)
        if not updated:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "job not found"))
            return
        await client.send_response(ok_response(frame.id, _job_dict(updated)))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        job_id_str = str(params.get("jobId") or params.get("id") or "") if isinstance(params, dict) else ""
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        deleted = await _store().delete(job_id)
        await client.send_response(ok_response(frame.id, {"deleted": deleted}))

    async def handle_toggle(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        job_id_str = str(params.get("jobId") or params.get("id") or "") if isinstance(params, dict) else ""
        enabled = bool(params.get("enabled", True)) if isinstance(params, dict) else True
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        updated = await _store().update(job_id, {"enabled": enabled})
        if not updated:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "job not found"))
            return
        await client.send_response(ok_response(frame.id, {"enabled": enabled}))

    return {
        "cron.list":   handle_list,
        "cron.get":    handle_get,
        "cron.create": handle_create,
        "cron.update": handle_update,
        "cron.delete": handle_delete,
        "cron.toggle": handle_toggle,
    }

"""skills.* WS RPC methods.

Mirrors Go's internal/gateway/methods/skills.go.
"""
from __future__ import annotations

import uuid

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_skills_methods(pool):
    from pyclaw.store.pg.skills import PGSkillStore

    def _store():
        return PGSkillStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        limit = int((params.get("limit") or 50) if isinstance(params, dict) else 50)
        skills = await _store().list(owner_id=client.user_id, limit=limit)
        await client.send_response(ok_response(frame.id, {
            "skills": [s.model_dump(mode="json") for s in skills],
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        skill_id_str = str(params.get("id") or params.get("skillId") or "") if isinstance(params, dict) else ""
        if not skill_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            skill_id = uuid.UUID(skill_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        skill = await _store().get(skill_id)
        if not skill:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "skill not found"))
            return
        await client.send_response(ok_response(frame.id, skill.model_dump(mode="json")))

    async def handle_update(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        skill_id_str = str(params.get("id") or params.get("skillId") or "")
        if not skill_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            skill_id = uuid.UUID(skill_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        updates = {k: v for k, v in params.items() if k not in ("id", "skillId")}
        updated = await _store().update(skill_id, updates)
        if not updated:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "skill not found"))
            return
        await client.send_response(ok_response(frame.id, updated.model_dump(mode="json")))

    async def handle_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        skill_id_str = str(params.get("id") or params.get("skillId") or "") if isinstance(params, dict) else ""
        if not skill_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "id required"))
            return
        try:
            skill_id = uuid.UUID(skill_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid id"))
            return
        deleted = await _store().delete(skill_id)
        await client.send_response(ok_response(frame.id, {"deleted": deleted}))

    return {
        "skills.list":   handle_list,
        "skills.get":    handle_get,
        "skills.update": handle_update,
        "skills.delete": handle_delete,
    }

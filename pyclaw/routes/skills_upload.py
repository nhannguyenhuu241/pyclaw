"""Skills file upload + versions — /v1/skills/{id}/content and /v1/skills/{id}/versions

Mirrors Go's internal/http/skills_upload.go + skills_versions.go.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.skills import PGSkillStore

router = APIRouter(prefix="/v1/skills", tags=["skills"])


@router.post("/{skill_id}/content", dependencies=[Depends(authenticate)])
async def upload_skill_content(skill_id: UUID, request: Request) -> dict[str, Any]:
    """Upload SKILL.md content for a skill."""
    pool = db_module.get()
    store = PGSkillStore(pool)

    skill = await store.get(skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail={"error": "skill not found"})

    content_type = request.headers.get("content-type", "")
    if "multipart" in content_type:
        # Handle as form upload
        form = await request.form()
        file_field = form.get("file")
        if hasattr(file_field, "read"):
            content = (await file_field.read()).decode("utf-8", errors="replace")
        else:
            content = str(file_field or "")
    else:
        body = await request.body()
        content = body.decode("utf-8", errors="replace")

    if not content.strip():
        raise HTTPException(status_code=400, detail={"error": "content is required"})

    await store.set_content(skill_id, content)
    # Bump version
    await store.update(skill_id, {"version": (skill.version or 1) + 1})
    return {"skill_id": str(skill_id), "version": (skill.version or 1) + 1, "uploaded": True}


@router.get("/{skill_id}/content", dependencies=[Depends(authenticate)])
async def get_skill_content(skill_id: UUID) -> Any:
    """Get SKILL.md content for a skill."""
    pool = db_module.get()
    store = PGSkillStore(pool)
    content = await store.get_content(skill_id)
    if content is None:
        raise HTTPException(status_code=404, detail={"error": "skill content not found"})
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(content)


@router.get("/{skill_id}/versions", dependencies=[Depends(authenticate)])
async def list_skill_versions(skill_id: UUID) -> dict[str, Any]:
    """List skill version history (simplified — current version only)."""
    pool = db_module.get()
    store = PGSkillStore(pool)
    skill = await store.get(skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail={"error": "skill not found"})
    # Simplified: return current version info
    return {
        "skill_id": str(skill_id),
        "current_version": skill.version,
        "versions": [{"version": skill.version, "updated_at": skill.updated_at}],
    }

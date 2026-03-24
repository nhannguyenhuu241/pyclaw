"""Team HTTP endpoints — team attachments + team events.

Mirrors Go's internal/http/team_attachments.go + team_events.go.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/teams", tags=["teams"])


# ── Team attachments ──────────────────────────────────────────────────────────

@router.get("/{team_id}/attachments", dependencies=[Depends(authenticate)])
async def list_attachments(team_id: UUID) -> dict[str, Any]:
    """List attachments for a team (files in team workspace)."""
    workspace = Path(f"~/.goclaw/teams/{team_id}").expanduser()
    attachments = []
    if workspace.exists():
        for f in sorted(workspace.rglob("*")):
            if f.is_file():
                try:
                    stat = f.stat()
                    attachments.append({
                        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, str(f))),
                        "path": str(f.relative_to(workspace)),
                        "size": stat.st_size,
                        "modified": stat.st_mtime,
                    })
                except Exception:
                    pass
    return {"team_id": str(team_id), "attachments": attachments}


@router.get("/{team_id}/attachments/{attachment_id}/download", dependencies=[Depends(authenticate)])
async def download_attachment(team_id: UUID, attachment_id: str, request: Request) -> Response:
    """Download a team attachment by path."""
    path_param = str(request.query_params.get("path") or "")
    if not path_param:
        raise HTTPException(status_code=400, detail={"error": "path required"})
    workspace = Path(f"~/.goclaw/teams/{team_id}").expanduser()
    try:
        abs_path = (workspace / path_param).resolve()
        if not str(abs_path).startswith(str(workspace)):
            raise HTTPException(status_code=403, detail={"error": "access denied"})
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail={"error": "file not found"})
        import mimetypes
        mime, _ = mimetypes.guess_type(str(abs_path))
        return Response(
            content=abs_path.read_bytes(),
            media_type=mime or "application/octet-stream",
            headers={"Content-Disposition": f"attachment; filename={abs_path.name}"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail={"error": str(exc)})


# ── Team events ───────────────────────────────────────────────────────────────

@router.get("/{team_id}/events", dependencies=[Depends(authenticate)])
async def list_team_events(team_id: UUID, request: Request) -> dict[str, Any]:
    """List events (task history) for a team."""
    params = request.query_params
    limit = int(params.get("limit") or 50)
    offset = int(params.get("offset") or 0)

    # Read from activity_logs for team-related events
    try:
        store_module = __import__("pyclaw.store.pg.activity", fromlist=["PGActivityStore"])
        store = store_module.PGActivityStore(db_module.get())
        logs = await store.list(
            entity_type="team",
            entity_id=str(team_id),
            limit=limit,
            offset=offset,
        )
        return {
            "team_id": str(team_id),
            "events": [l.model_dump(mode="json") for l in logs],
        }
    except Exception:
        return {"team_id": str(team_id), "events": []}

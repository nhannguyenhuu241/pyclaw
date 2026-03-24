"""Workspace file endpoints — /v1/agents/{agent_id}/files

Mirrors Go's internal/http/files.go + storage.go.
CRUD for files within agent workspaces with path traversal protection.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse

from pyclaw import db as db_module
from pyclaw.auth import authenticate
from pyclaw.store.pg.agents import PGAgentStore

router = APIRouter(prefix="/v1/agents/{agent_id}/files", tags=["files"])


def _resolve_safe(workspace: str, rel_path: str) -> tuple[Path | None, str | None]:
    wp = Path(workspace).expanduser().resolve()
    try:
        abs_path = (wp / rel_path).resolve()
        if not str(abs_path).startswith(str(wp)):
            return None, "path traversal blocked"
        return abs_path, None
    except Exception as exc:
        return None, str(exc)


async def _get_agent_workspace(agent_id: UUID) -> str:
    store = PGAgentStore(db_module.get())
    agent = await store.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail={"error": "agent not found"})
    return agent.workspace or "."


@router.get("", dependencies=[Depends(authenticate)])
async def list_files(agent_id: UUID, request: Request) -> dict[str, Any]:
    """List files in agent workspace directory."""
    workspace = await _get_agent_workspace(agent_id)
    subdir = str(request.query_params.get("dir") or "")
    base_path = Path(workspace).expanduser()
    if subdir:
        list_path, err = _resolve_safe(workspace, subdir)
        if err:
            raise HTTPException(status_code=400, detail={"error": err})
    else:
        list_path = base_path

    if not list_path.exists():
        return {"files": []}

    files = []
    for f in sorted(list_path.iterdir()):
        try:
            stat = f.stat()
            files.append({
                "name": f.name,
                "path": str(f.relative_to(base_path)),
                "size": stat.st_size,
                "is_dir": f.is_dir(),
                "modified": stat.st_mtime,
            })
        except Exception:
            pass
    return {"files": files}


@router.get("/{path:path}", dependencies=[Depends(authenticate)])
async def read_file(agent_id: UUID, path: str) -> Response:
    """Read a file from agent workspace."""
    workspace = await _get_agent_workspace(agent_id)
    abs_path, err = _resolve_safe(workspace, path)
    if err:
        raise HTTPException(status_code=400, detail={"error": err})
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail={"error": "file not found"})
    if abs_path.is_dir():
        raise HTTPException(status_code=400, detail={"error": "path is a directory"})

    import mimetypes
    mime, _ = mimetypes.guess_type(path)
    content = abs_path.read_bytes()
    return Response(content=content, media_type=mime or "application/octet-stream")


@router.put("/{path:path}", dependencies=[Depends(authenticate)])
async def write_file(agent_id: UUID, path: str, request: Request) -> dict[str, Any]:
    """Write content to a file in agent workspace."""
    workspace = await _get_agent_workspace(agent_id)
    abs_path, err = _resolve_safe(workspace, path)
    if err:
        raise HTTPException(status_code=400, detail={"error": err})
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    abs_path.write_bytes(body)
    return {"path": path, "size": len(body), "written": True}


@router.delete("/{path:path}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_file(agent_id: UUID, path: str) -> None:
    """Delete a file from agent workspace."""
    workspace = await _get_agent_workspace(agent_id)
    abs_path, err = _resolve_safe(workspace, path)
    if err:
        raise HTTPException(status_code=400, detail={"error": err})
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail={"error": "file not found"})
    if abs_path.is_dir():
        raise HTTPException(status_code=400, detail={"error": "cannot delete directory"})
    abs_path.unlink()

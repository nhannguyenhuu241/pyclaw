"""Storage endpoints — /v1/storage/files

Mirrors Go's internal/http/storage.go.
Global storage (not agent-specific) file browser and manager.
"""
from __future__ import annotations
import mimetypes
from pathlib import Path
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pyclaw.auth import authenticate
from pyclaw.config import get as get_config

router = APIRouter(prefix="/v1/storage", tags=["storage"])


def _base_dir() -> Path:
    cfg = get_config()
    p = Path(cfg.data_dir or "~/.goclaw").expanduser() / "storage"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe(base: Path, rel: str) -> Path:
    abs_path = (base / rel).resolve()
    if not str(abs_path).startswith(str(base)):
        raise HTTPException(status_code=403, detail={"error": "path traversal blocked"})
    return abs_path


@router.get("/files", dependencies=[Depends(authenticate)])
async def list_storage_files(request: Request) -> dict[str, Any]:
    base = _base_dir()
    prefix = str(request.query_params.get("prefix") or "")
    files = []
    search_root = (base / prefix).resolve() if prefix else base
    if search_root.exists():
        for f in sorted(search_root.rglob("*")):
            if f.is_file():
                try:
                    s = f.stat()
                    files.append({"path": str(f.relative_to(base)), "size": s.st_size, "modified": s.st_mtime})
                except Exception:
                    pass
    return {"files": files, "base": str(base)}


@router.get("/files/{path:path}", dependencies=[Depends(authenticate)])
async def read_storage_file(path: str) -> Response:
    abs_path = _safe(_base_dir(), path)
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail={"error": "file not found"})
    mime, _ = mimetypes.guess_type(path)
    return Response(content=abs_path.read_bytes(), media_type=mime or "application/octet-stream")


@router.delete("/files/{path:path}", status_code=204, dependencies=[Depends(authenticate)])
async def delete_storage_file(path: str) -> None:
    abs_path = _safe(_base_dir(), path)
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail={"error": "file not found"})
    abs_path.unlink()


@router.get("/size", dependencies=[Depends(authenticate)])
async def get_storage_size() -> dict[str, Any]:
    base = _base_dir()
    total = sum(f.stat().st_size for f in base.rglob("*") if f.is_file())
    return {"bytes": total, "mb": round(total / 1024 / 1024, 2), "path": str(base)}

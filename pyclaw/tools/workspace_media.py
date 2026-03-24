"""Workspace media utilities."""
from __future__ import annotations
import os

def workspace_media_path(workspace: str, filename: str) -> str:
    """Return path to media file in workspace media directory."""
    media_dir = os.path.join(workspace, "media")
    os.makedirs(media_dir, exist_ok=True)
    return os.path.join(media_dir, filename)

def list_workspace_media(workspace: str) -> list[str]:
    """List media files in workspace."""
    media_dir = os.path.join(workspace, "media")
    if not os.path.isdir(media_dir):
        return []
    return [
        os.path.join(media_dir, f)
        for f in os.listdir(media_dir)
        if os.path.isfile(os.path.join(media_dir, f))
    ]

__all__ = ["workspace_media_path", "list_workspace_media"]

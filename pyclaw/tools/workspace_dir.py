"""Workspace directory utilities — mirrors Go internal/tools/workspace_dir.go."""
from __future__ import annotations

import json
import os
from uuid import UUID

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024   # 10MB
MAX_FILES_PER_SCOPE = 100

# Executable file types blocked in team workspaces
BLOCKED_EXTENSIONS = {
    ".exe", ".sh", ".bat", ".cmd", ".ps1",
    ".com", ".msi", ".scr",
}


def workspace_dir(base_dir: str, team_id: UUID, chat_id: str = "") -> str:
    """Return disk directory for a team workspace scope.

    - chat_id="" → team root: {base_dir}/teams/{team_id}/        (shared mode)
    - chat_id="x" → per-chat: {base_dir}/teams/{team_id}/{chat_id}/ (isolated mode)

    Creates directory with 0o750 if not exists.
    """
    path = os.path.join(base_dir, "teams", str(team_id))
    if chat_id:
        path = os.path.join(path, chat_id)
    os.makedirs(path, mode=0o750, exist_ok=True)
    return path


def is_shared_workspace(settings: bytes | str | dict | None) -> bool:
    """Return True if team workspace_scope is "shared"."""
    if not settings:
        return False
    if isinstance(settings, (bytes, str)):
        try:
            s = json.loads(settings)
        except (json.JSONDecodeError, ValueError):
            return False
    elif isinstance(settings, dict):
        s = settings
    else:
        return False
    return s.get("workspace_scope") == "shared"


def is_blocked_extension(path: str) -> bool:
    """Return True if file extension is blocked in team workspaces."""
    _, ext = os.path.splitext(path)
    return ext.lower() in BLOCKED_EXTENSIONS

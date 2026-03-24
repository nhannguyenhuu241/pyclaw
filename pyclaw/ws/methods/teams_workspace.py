"""teams.workspace.* WS RPC methods — team shared file workspace.

Mirrors Go's internal/gateway/methods/teams_workspace.go.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_teams_workspace_methods(pool=None):
    from pyclaw.store.pg.teams import PGTeamStore

    def _store():
        return PGTeamStore(pool)

    async def handle_list(client: WSClient, frame: RequestFrame) -> None:
        """List files in team shared workspace."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        team_id_str = str(params.get("teamId") or "") if isinstance(params, dict) else ""
        if not team_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId required"))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return

        team = await _store().get(team_id)
        if not team:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "team not found"))
            return

        # List files from team workspace directory
        workspace = f"~/.goclaw/teams/{team_id_str}"
        ws_path = Path(workspace).expanduser()
        files = []
        if ws_path.exists():
            for f in sorted(ws_path.rglob("*")):
                if f.is_file():
                    try:
                        stat = f.stat()
                        files.append({
                            "path": str(f.relative_to(ws_path)),
                            "size": stat.st_size,
                            "modified": stat.st_mtime,
                        })
                    except Exception:
                        pass

        await client.send_response(ok_response(frame.id, {
            "team_id": team_id_str,
            "files": files,
            "workspace": workspace,
        }))

    async def handle_get(client: WSClient, frame: RequestFrame) -> None:
        """Get content of a team workspace file."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        file_path = str(params.get("path") or "")
        if not team_id_str or not file_path:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and path required"))
            return

        workspace = Path(f"~/.goclaw/teams/{team_id_str}").expanduser()
        try:
            abs_path = (workspace / file_path).resolve()
            if not str(abs_path).startswith(str(workspace)):
                await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "path traversal blocked"))
                return
            if not abs_path.exists():
                await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "file not found"))
                return
            content = abs_path.read_text(encoding="utf-8", errors="replace")
            await client.send_response(ok_response(frame.id, {
                "path": file_path,
                "content": content[:50000],
                "size": len(content),
            }))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "internal_error", str(exc)))

    async def handle_upload(client: WSClient, frame: RequestFrame) -> None:
        """Write a file to team workspace."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        file_path = str(params.get("path") or "")
        content = str(params.get("content") or "")
        if not team_id_str or not file_path:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and path required"))
            return

        workspace = Path(f"~/.goclaw/teams/{team_id_str}").expanduser()
        try:
            abs_path = (workspace / file_path).resolve()
            if not str(abs_path).startswith(str(workspace)):
                await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "path traversal blocked"))
                return
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_text(content, encoding="utf-8")
            await client.send_response(ok_response(frame.id, {
                "path": file_path,
                "size": len(content),
                "uploaded": True,
            }))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "internal_error", str(exc)))

    return {
        "teams.workspace.list":   handle_list,
        "teams.workspace.get":    handle_get,
        "teams.workspace.upload": handle_upload,
    }

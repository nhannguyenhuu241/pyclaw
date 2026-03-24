"""Workspace interceptor for team workspaces."""
from __future__ import annotations
from typing import Optional

class WorkspaceInterceptor:
    """Routes tool file operations to team workspace when in team context."""
    
    def __init__(self, team_workspace: str = "", chat_id: str = "") -> None:
        self._workspace = team_workspace
        self._chat_id = chat_id
    
    def resolve_workspace(self, base_workspace: str) -> str:
        return self._workspace or base_workspace
    
    def set_workspace(self, workspace: str) -> None:
        self._workspace = workspace

__all__ = ["WorkspaceInterceptor"]

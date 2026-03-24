"""Sandbox filesystem bridge — safe file access in sandbox containers."""
from __future__ import annotations
import os

class FsBridge:
    """Provides safe file operations within a sandbox workspace."""
    
    def __init__(self, workspace: str, sandbox_key: str = "") -> None:
        self._workspace = os.path.realpath(workspace)
        self._sandbox_key = sandbox_key
    
    def safe_path(self, path: str) -> str:
        """Resolve and validate path within workspace."""
        if not os.path.isabs(path):
            path = os.path.join(self._workspace, path)
        resolved = os.path.realpath(path)
        if not resolved.startswith(self._workspace + os.sep) and resolved != self._workspace:
            raise ValueError(f"path traversal detected: {path}")
        return resolved
    
    def read(self, path: str) -> bytes:
        return open(self.safe_path(path), "rb").read()
    
    def write(self, path: str, data: bytes) -> None:
        safe = self.safe_path(path)
        os.makedirs(os.path.dirname(safe), exist_ok=True)
        with open(safe, "wb") as f:
            f.write(data)
    
    def exists(self, path: str) -> bool:
        try:
            return os.path.exists(self.safe_path(path))
        except ValueError:
            return False

__all__ = ["FsBridge"]

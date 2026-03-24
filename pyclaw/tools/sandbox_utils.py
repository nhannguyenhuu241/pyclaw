"""Sandbox utilities."""
import os

def is_in_docker() -> bool:
    return os.path.exists("/.dockerenv")

def get_sandbox_workspace(base: str, scope: str = "session") -> str:
    return base

__all__ = ["is_in_docker", "get_sandbox_workspace"]

"""Sandbox mode + access constants — mirrors Go internal/sandbox/sandbox.go."""
from __future__ import annotations
from enum import Enum

class Mode(str, Enum):
    OFF = "off"
    NON_MAIN = "non-main"
    ALL = "all"

class Access(str, Enum):
    NONE = "none"
    RO = "ro"
    RW = "rw"

class Scope(str, Enum):
    SESSION = "session"
    AGENT = "agent"
    SHARED = "shared"

def is_sandboxed(mode: Mode, agent_id: str) -> bool:
    if mode == Mode.OFF:
        return False
    if mode == Mode.ALL:
        return True
    if mode == Mode.NON_MAIN:
        return agent_id != "main"
    return False

__all__ = ["Mode", "Access", "Scope", "is_sandboxed"]

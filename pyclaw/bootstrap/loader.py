"""Bootstrap file loader — reads SOUL.md, IDENTITY.md and other system prompts.

Mirrors Go's internal/bootstrap/files.go.
Files are located relative to the data_dir config value.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.bootstrap")

_DEFAULT_SOUL = """You are a helpful AI assistant powered by GoClaw.
You have access to tools that help you complete tasks effectively.
Always be accurate, helpful, and concise."""

_DEFAULT_IDENTITY = """You are running inside the GoClaw AI gateway.
Follow the user's instructions carefully and use available tools when needed."""


@dataclass
class SystemFiles:
    soul: str = ""
    identity: str = ""
    extra: dict[str, str] = field(default_factory=dict)


_files: Optional[SystemFiles] = None


def load_system_files(data_dir: str = "") -> SystemFiles:
    """Load SOUL.md, IDENTITY.md from data_dir/bootstrap/ or bundled templates. Uses defaults if missing."""
    global _files

    base = Path(data_dir).expanduser() if data_dir else Path.home() / ".goclaw"
    bootstrap_dir = base / "bootstrap"

    # Bundled templates (packaged with pyclaw)
    _bundled = Path(__file__).parent / "templates"

    def _load(filename: str) -> str | None:
        # User data dir takes precedence over bundled templates
        user = _read_file(bootstrap_dir / filename)
        if user:
            return user
        return _read_file(_bundled / filename)

    soul = _load("SOUL.md") or _DEFAULT_SOUL
    identity = _load("IDENTITY.md") or _DEFAULT_IDENTITY

    # Load extra .md files: bundled templates first, then user overrides
    extra: dict[str, str] = {}
    for f in sorted(_bundled.glob("*.md")):
        if f.name not in ("SOUL.md", "IDENTITY.md"):
            content = _read_file(f)
            if content:
                extra[f.stem] = content
    # User overrides
    if bootstrap_dir.exists():
        for f in sorted(bootstrap_dir.glob("*.md")):
            if f.name not in ("SOUL.md", "IDENTITY.md"):
                content = _read_file(f)
                if content:
                    extra[f.stem] = content  # overrides bundled

    _files = SystemFiles(soul=soul, identity=identity, extra=extra)
    logger.info("bootstrap.loaded",
                soul_chars=len(soul),
                identity_chars=len(identity),
                extra_count=len(extra))
    return _files


def _read_file(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("bootstrap.read_failed", path=str(path), error=str(exc))
        return None


def get_soul() -> str:
    global _files
    if _files is None:
        load_system_files()
    return _files.soul if _files else _DEFAULT_SOUL


def get_identity() -> str:
    global _files
    if _files is None:
        load_system_files()
    return _files.identity if _files else _DEFAULT_IDENTITY

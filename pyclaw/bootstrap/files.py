"""Bootstrap template file constants and reading. Mirror Go internal/bootstrap/files.go."""
from __future__ import annotations
import os
import logging

logger = logging.getLogger("pyclaw.bootstrap.files")

# Bootstrap template file names
SOUL_FILE = "SOUL.md"
IDENTITY_FILE = "IDENTITY.md"
USER_PREDEFINED_FILE = "USER_PREDEFINED.md"
USER_OPEN_FILE = "USER.md"
TOOLS_FILE = "TOOLS.md"
TEAM_FILE = "TEAM.md"

_TEMPLATES: dict[str, str] = {}


def register_template(name: str, content: str) -> None:
    """Register a bootstrap template."""
    _TEMPLATES[name] = content


def read_template(name: str, templates_dir: str = "") -> str:
    """Read a bootstrap template by name."""
    # Check in-memory registry first
    if name in _TEMPLATES:
        return _TEMPLATES[name]

    # Try to read from disk
    if templates_dir:
        path = os.path.join(templates_dir, name)
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    return f.read()
            except OSError as exc:
                logger.debug("bootstrap: failed to read %s: %s", path, exc)

    return ""


def get_template_names() -> list[str]:
    return [SOUL_FILE, IDENTITY_FILE, USER_PREDEFINED_FILE, USER_OPEN_FILE, TOOLS_FILE, TEAM_FILE]


__all__ = [
    "SOUL_FILE", "IDENTITY_FILE", "USER_PREDEFINED_FILE", "USER_OPEN_FILE",
    "TOOLS_FILE", "TEAM_FILE", "register_template", "read_template", "get_template_names",
]

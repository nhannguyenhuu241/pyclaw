"""Bootstrap seed — seeds template files into agent workspace.

Mirrors Go internal/bootstrap/seed.go.
"""
from __future__ import annotations
import os
import logging

logger = logging.getLogger("pyclaw.bootstrap.seed")

TEMPLATE_FILES = ["AGENTS.md", "SOUL.md", "TOOLS.md", "IDENTITY.md", "USER.md"]


def ensure_workspace_files(workspace_dir: str, templates_dir: str = "") -> list[str]:
    """Seed bootstrap template files into workspace directory.
    
    Only writes files that don't already exist (won't overwrite).
    Returns list of files that were created.
    """
    os.makedirs(workspace_dir, exist_ok=True)
    
    agents_path = os.path.join(workspace_dir, "AGENTS.md")
    is_brand_new = not os.path.exists(agents_path)
    
    created = []
    for name in TEMPLATE_FILES:
        dest = os.path.join(workspace_dir, name)
        if os.path.exists(dest):
            continue
        
        content = _read_template(name, templates_dir)
        if not content:
            continue
        
        try:
            with open(dest, "w", encoding="utf-8") as f:
                f.write(content)
            created.append(name)
            logger.info("bootstrap: seeded %s", name)
        except OSError as exc:
            logger.warning("bootstrap: failed to seed %s: %s", name, exc)
    
    if is_brand_new:
        _seed_bootstrap(workspace_dir, templates_dir, created)
    
    return created


def _read_template(name: str, templates_dir: str = "") -> str:
    """Read a template file from templates_dir or registry."""
    from pyclaw.bootstrap.files import read_template
    return read_template(name, templates_dir)


def _seed_bootstrap(workspace_dir: str, templates_dir: str, created: list[str]) -> None:
    """Seed BOOTSTRAP.md only for brand-new workspaces."""
    name = "BOOTSTRAP.md"
    dest = os.path.join(workspace_dir, name)
    if os.path.exists(dest):
        return
    content = _read_template(name, templates_dir)
    if content:
        try:
            with open(dest, "w", encoding="utf-8") as f:
                f.write(content)
            created.append(name)
        except OSError:
            pass


__all__ = ["ensure_workspace_files", "TEMPLATE_FILES"]

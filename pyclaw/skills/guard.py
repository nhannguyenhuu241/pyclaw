"""Skills execution guard — validates skill execution context."""
from __future__ import annotations
import os
import logging

logger = logging.getLogger("pyclaw.skills.guard")

def is_allowed_skill_path(path: str, skills_dir: str) -> bool:
    """Check if skill file path is within allowed skills directory."""
    if not skills_dir:
        return True
    real_path = os.path.realpath(path)
    real_skills = os.path.realpath(skills_dir)
    return real_path.startswith(real_skills + os.sep)

def validate_skill_content(content: str, max_size: int = 1024 * 1024) -> tuple[bool, str]:
    """Validate skill content. Returns (valid, error_message)."""
    if not content:
        return False, "skill content is empty"
    if len(content) > max_size:
        return False, f"skill content too large: {len(content)} > {max_size}"
    return True, ""

def check_skill_execution_safety(skill_path: str, workspace: str) -> tuple[bool, str]:
    """Check if skill execution is safe."""
    if ".." in skill_path:
        return False, "path traversal detected in skill path"
    if os.path.isabs(skill_path) and workspace and not skill_path.startswith(workspace):
        return False, "skill path outside workspace"
    return True, ""

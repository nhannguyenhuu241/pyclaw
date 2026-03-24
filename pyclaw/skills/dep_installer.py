"""Skill dependency installer — pip install for missing skill deps."""
from __future__ import annotations
import asyncio
import logging
import sys

logger = logging.getLogger("pyclaw.skills.dep_installer")


async def install_deps(packages: list[str], timeout: float = 120.0) -> tuple[bool, str]:
    """Install Python packages using pip. Returns (success, output)."""
    if not packages:
        return True, "no packages to install"

    cmd = [sys.executable, "-m", "pip", "install", "--quiet"] + packages
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return False, f"timeout after {timeout}s"

        if proc.returncode == 0:
            return True, stdout.decode()
        return False, stderr.decode()
    except Exception as exc:
        return False, str(exc)


async def install_skill_deps(skill_content: str) -> tuple[bool, str]:
    """Parse and install skill deps from frontmatter."""
    from pyclaw.skills.dep_checker import parse_deps_from_frontmatter, check_deps
    from pyclaw.skills.helpers import extract_frontmatter

    frontmatter = extract_frontmatter(skill_content)
    deps = parse_deps_from_frontmatter(frontmatter)
    if not deps:
        return True, "no dependencies required"

    satisfied, missing = check_deps(deps)
    if satisfied:
        return True, "all dependencies already installed"

    return await install_deps(missing)


__all__ = ["install_deps", "install_skill_deps"]

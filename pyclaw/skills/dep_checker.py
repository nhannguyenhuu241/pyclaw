"""Skill dependency checker — verifies required packages are installed."""
from __future__ import annotations
import importlib
import logging

logger = logging.getLogger("pyclaw.skills.dep_checker")

def check_deps(deps: list[str]) -> tuple[bool, list[str]]:
    """Check if all required Python packages are importable.

    Returns (all_satisfied, missing_packages).
    """
    missing = []
    for dep in deps:
        package_name = dep.split(">=")[0].split("==")[0].split("[")[0].strip()
        package_name = package_name.replace("-", "_")
        try:
            importlib.import_module(package_name)
        except ImportError:
            missing.append(dep)
    return len(missing) == 0, missing

def parse_deps_from_frontmatter(frontmatter: dict) -> list[str]:
    """Extract dependency list from skill frontmatter."""
    deps = frontmatter.get("deps", frontmatter.get("dependencies", []))
    if isinstance(deps, str):
        return [d.strip() for d in deps.split(",") if d.strip()]
    return list(deps) if deps else []

async def check_skill_deps(skill_content: str) -> tuple[bool, list[str]]:
    """Parse and check skill dependencies."""
    from pyclaw.skills.helpers import extract_frontmatter
    frontmatter = extract_frontmatter(skill_content)
    deps = parse_deps_from_frontmatter(frontmatter)
    if not deps:
        return True, []
    return check_deps(deps)

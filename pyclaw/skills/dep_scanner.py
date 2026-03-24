"""Skill dependency scanner — scans all skills for dep status."""
from __future__ import annotations
import os
import logging

logger = logging.getLogger("pyclaw.skills.dep_scanner")


async def scan_skills_deps(skills_dir: str) -> list[dict]:
    """Scan all skills and check their dependency status.

    Returns list of {skill_path, deps, satisfied, missing} dicts.
    """
    from pyclaw.skills.dep_checker import parse_deps_from_frontmatter, check_deps
    from pyclaw.skills.helpers import extract_frontmatter

    results = []
    if not os.path.isdir(skills_dir):
        return results

    for root, _, files in os.walk(skills_dir):
        for fname in files:
            if fname.upper() == "SKILL.MD":
                path = os.path.join(root, fname)
                try:
                    with open(path, encoding="utf-8") as f:
                        content = f.read()
                    fm = extract_frontmatter(content)
                    deps = parse_deps_from_frontmatter(fm)
                    satisfied, missing = check_deps(deps) if deps else (True, [])
                    results.append({
                        "skill_path": path,
                        "deps": deps,
                        "satisfied": satisfied,
                        "missing": missing,
                    })
                except Exception as exc:
                    logger.warning("dep_scanner: error reading %s: %s", path, exc)
    return results


__all__ = ["scan_skills_deps"]

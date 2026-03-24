"""SKILL.md loader — parse skill files into SkillMeta objects.

Mirrors Go's internal/skills/loader.go.

SKILL.md format:
    ---
    name: my-skill
    description: What this skill does
    version: 1
    tags: [tag1, tag2]
    ---
    # Content here...
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.skills.loader")

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)", re.DOTALL)


@dataclass
class SkillMeta:
    """Parsed SKILL.md metadata + content."""
    name: str = ""
    slug: str = ""
    description: str = ""
    version: int = 1
    tags: list[str] = field(default_factory=list)
    content: str = ""
    file_path: str = ""
    file_size: int = 0


def load_skill_file(path: str | Path) -> Optional[SkillMeta]:
    """Parse a SKILL.md file. Returns None on error."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except Exception as exc:
        logger.warning("skills.load_failed", path=str(path), error=str(exc))
        return None

    return _parse_skill(raw, str(path))


def _parse_skill(raw: str, file_path: str = "") -> Optional[SkillMeta]:
    meta = SkillMeta(file_path=file_path, file_size=len(raw.encode()))

    m = _FRONTMATTER_RE.match(raw)
    if m:
        front = m.group(1)
        meta.content = m.group(2).strip()
        _parse_frontmatter(front, meta)
    else:
        meta.content = raw.strip()
        # Derive name from parent dir when file is SKILL.md, else from stem
        if file_path:
            p = Path(file_path)
            if p.name.upper() == "SKILL.MD" and p.parent.name:
                meta.name = p.parent.name
            else:
                meta.name = p.stem
            meta.slug = _slugify(meta.name)

    if not meta.slug and meta.name:
        meta.slug = _slugify(meta.name)

    return meta


def _parse_frontmatter(text: str, meta: SkillMeta) -> None:
    """Parse simple YAML-like frontmatter (no full YAML parser dependency)."""
    for line in text.splitlines():
        line = line.strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()

        if key == "name":
            meta.name = value
        elif key == "slug":
            meta.slug = value
        elif key == "description":
            meta.description = value
        elif key == "version":
            try:
                meta.version = int(value)
            except ValueError:
                pass
        elif key == "tags":
            # Parse [tag1, tag2] or "tag1, tag2"
            value = value.strip("[]")
            meta.tags = [t.strip().strip("\"'") for t in value.split(",") if t.strip()]


def _slugify(name: str) -> str:
    """Convert name to slug (lowercase, hyphens)."""
    slug = name.lower()
    slug = re.sub(r"[^a-z0-9-]", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


class SkillLoader:
    """Watch a directory for SKILL.md files and maintain an in-memory index."""

    def __init__(self, skill_dir: str | Path) -> None:
        self._dir = Path(skill_dir)
        self._skills: dict[str, SkillMeta] = {}

    def load_all(self) -> list[SkillMeta]:
        """Load/reload all SKILL.md files from the directory."""
        self._skills.clear()
        if not self._dir.exists():
            return []

        loaded = []
        for f in sorted(self._dir.rglob("SKILL.md")):
            meta = load_skill_file(f)
            if meta and meta.slug:
                self._skills[meta.slug] = meta
                loaded.append(meta)

        logger.info("skills.loaded", count=len(loaded), dir=str(self._dir))
        return loaded

    def get(self, slug: str) -> Optional[SkillMeta]:
        return self._skills.get(slug)

    def list(self) -> list[SkillMeta]:
        return list(self._skills.values())

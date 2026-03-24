"""Skill seeder — load built-in skills into DB on startup.

Mirrors Go's internal/skills/seeder.go.
Scans bootstrap/skills/ directory, upserts to DB if version changed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.skills.seeder")

_BOOTSTRAP_SKILLS_DIR = Path(__file__).parent.parent / "bootstrap" / "skills"


async def seed_skills(pool: Any, skills_dir: str = "") -> int:
    """Scan skills directory and upsert skills to DB. Returns count seeded."""
    from pyclaw.skills.loader import SkillLoader
    from pyclaw.store.pg.skills import PGSkillStore
    from pyclaw.store.models import SkillData

    base_dir = Path(skills_dir) if skills_dir else _BOOTSTRAP_SKILLS_DIR
    if not base_dir.exists():
        return 0

    loader = SkillLoader(base_dir)
    metas = loader.load_all()
    if not metas:
        return 0

    store = PGSkillStore(pool)
    seeded = 0

    for meta in metas:
        if not meta.slug:
            continue
        # Check if skill already exists at this version
        existing = await store.get_by_slug(meta.slug, owner_id="system")
        if existing and existing.version >= meta.version:
            continue  # No update needed

        skill = SkillData(
            name=meta.name,
            slug=meta.slug,
            description=meta.description,
            owner_id="system",
            visibility="public",
            version=meta.version,
            tags=meta.tags,
            file_path=meta.file_path,
            file_size=meta.file_size,
        )
        try:
            if existing:
                await store.update(existing.id, {
                    "version": meta.version,
                    "description": meta.description,
                    "tags": meta.tags,
                })
                if meta.content:
                    await store.set_content(existing.id, meta.content)
            else:
                created = await store.create(skill)
                if meta.content:
                    await store.set_content(created.id, meta.content)
            seeded += 1
            logger.info("skills.seeded", slug=meta.slug, version=meta.version)
        except Exception as exc:
            logger.warning("skills.seed_failed", slug=meta.slug, error=str(exc))

    return seeded

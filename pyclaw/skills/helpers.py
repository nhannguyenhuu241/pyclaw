"""Skills helper utilities."""
from __future__ import annotations
import os
import hashlib

def skill_file_hash(path: str) -> str:
    """Compute SHA-256 hash of a skill file."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""

def skill_slug_from_name(name: str) -> str:
    """Convert skill name to URL-safe slug."""
    import re
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:64] or "skill"

def extract_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from skill content."""
    if not content.startswith("---"):
        return {}
    end = content.find("---", 3)
    if end < 0:
        return {}
    try:
        import yaml
        return yaml.safe_load(content[3:end]) or {}
    except Exception:
        return {}

def normalize_skill_path(path: str, base_dir: str) -> str:
    """Normalize skill file path relative to base directory."""
    if not os.path.isabs(path):
        path = os.path.join(base_dir, path)
    return os.path.normpath(path)

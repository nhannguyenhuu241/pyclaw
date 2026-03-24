"""Store validation utilities — mirrors Go internal/store/validate.go."""
import re

_SLUG_RE = re.compile(r'^[a-z0-9]([a-z0-9-]*[a-z0-9])?$')
_USER_ID_MAX = 256


def validate_slug(slug: str) -> tuple[bool, str]:
    """Validate a slug (lowercase alphanumeric + hyphens)."""
    if not slug:
        return False, "slug is empty"
    if len(slug) > 64:
        return False, "slug too long (max 64)"
    if not _SLUG_RE.match(slug):
        return False, "slug must be lowercase alphanumeric with hyphens"
    return True, ""


def validate_user_id(user_id: str) -> tuple[bool, str]:
    """Validate a user ID."""
    if not user_id:
        return False, "user_id is empty"
    if len(user_id) > _USER_ID_MAX:
        return False, f"user_id too long (max {_USER_ID_MAX})"
    return True, ""


__all__ = ["validate_slug", "validate_user_id"]

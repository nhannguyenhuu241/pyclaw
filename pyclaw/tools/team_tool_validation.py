"""Team tool validation."""
from __future__ import annotations
def validate_team_id(team_id: str) -> bool:
    return bool(team_id and len(team_id) > 0)
__all__ = ["validate_team_id"]

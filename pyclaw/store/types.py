"""Store types — mirrors Go internal/store/types.go."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4
import uuid as _uuid


def gen_new_id() -> UUID:
    """Generate a new UUID v7 (time-ordered). Falls back to UUID v4."""
    try:
        return UUID(int=_uuid.uuid7().int)
    except AttributeError:
        return uuid4()


@dataclass
class BaseModel:
    id: UUID = None
    created_at: datetime = None
    updated_at: datetime = None


@dataclass
class StoreConfig:
    postgres_dsn: str = ""
    skills_storage_dir: str = ""
    workspace: str = ""
    global_skills_dir: str = ""
    builtin_skills_dir: str = ""
    encryption_key: str = ""

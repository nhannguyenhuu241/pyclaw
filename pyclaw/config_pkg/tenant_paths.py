"""Tenant-scoped path helpers — mirrors Go internal/config/tenant_paths.go."""
from __future__ import annotations

import os
from uuid import UUID

MASTER_TENANT_ID = UUID("0193a5b0-7000-7000-8000-000000000001")

_SEP = os.sep


def _safe_join(base: str, *parts: str) -> str:
    """os.path.join with path-traversal guard — slug must stay under base."""
    result = os.path.join(base, *parts)
    base_prefix = base.rstrip(_SEP) + _SEP
    if not (result + _SEP).startswith(base_prefix):
        # Fallback to UUID-based path to prevent traversal
        return os.path.join(base, str(parts[-1]))
    return result


def tenant_data_dir(data_dir: str, tenant_id: UUID, tenant_slug: str) -> str:
    """Return data directory root for a tenant.

    Master tenant returns data_dir unchanged (backward compat).
    Other tenants return data_dir/tenants/{slug}/.
    """
    if tenant_id == MASTER_TENANT_ID:
        return data_dir
    tenants_base = os.path.join(data_dir, "tenants")
    result = os.path.join(tenants_base, tenant_slug)
    if not (result + _SEP).startswith(tenants_base + _SEP):
        return os.path.join(tenants_base, str(tenant_id))
    return result


def tenant_workspace(workspace: str, tenant_id: UUID, tenant_slug: str) -> str:
    """Return workspace root for a tenant."""
    if tenant_id == MASTER_TENANT_ID:
        return workspace
    tenants_base = os.path.join(workspace, "tenants")
    result = os.path.join(tenants_base, tenant_slug)
    if not (result + _SEP).startswith(tenants_base + _SEP):
        return os.path.join(tenants_base, str(tenant_id))
    return result


def tenant_team_dir(data_dir: str, tenant_id: UUID, tenant_slug: str, team_id: UUID) -> str:
    """Return team workspace directory for a tenant."""
    base = tenant_data_dir(data_dir, tenant_id, tenant_slug)
    return os.path.join(base, "teams", str(team_id))


def tenant_skills_store_dir(data_dir: str, tenant_id: UUID, tenant_slug: str) -> str:
    """Return managed skills directory for a tenant."""
    return os.path.join(tenant_data_dir(data_dir, tenant_id, tenant_slug), "skills-store")


def tenant_media_dir(data_dir: str, tenant_id: UUID, tenant_slug: str) -> str:
    """Return media storage directory for a tenant."""
    return os.path.join(tenant_data_dir(data_dir, tenant_id, tenant_slug), "media")

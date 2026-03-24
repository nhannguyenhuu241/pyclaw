"""Tenant store — re-exports PGTenantStore from tenants."""
from __future__ import annotations

from pyclaw.store.pg.tenants import PGTenantStore

__all__ = ["PGTenantStore"]

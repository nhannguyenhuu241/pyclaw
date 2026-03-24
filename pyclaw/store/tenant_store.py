"""Store interface re-export — TenantStore."""
try:
    from pyclaw.store.protocols import TenantStore
    __all__ = ["TenantStore"]
except ImportError:
    TenantStore = None
    __all__ = ["TenantStore"]

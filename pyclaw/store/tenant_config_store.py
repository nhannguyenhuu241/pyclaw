"""Store interface re-export — TenantConfigStore."""
try:
    from pyclaw.store.protocols import TenantConfigStore
    __all__ = ["TenantConfigStore"]
except ImportError:
    TenantConfigStore = None
    __all__ = ["TenantConfigStore"]

"""Store interface re-export — ConfigPermissionStore."""
try:
    from pyclaw.store.protocols import ConfigPermissionStore
    __all__ = ["ConfigPermissionStore"]
except ImportError:
    ConfigPermissionStore = None
    __all__ = ["ConfigPermissionStore"]

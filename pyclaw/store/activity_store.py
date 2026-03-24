"""Store interface re-export — ActivityStore."""
try:
    from pyclaw.store.protocols import ActivityStore
    __all__ = ["ActivityStore"]
except ImportError:
    ActivityStore = None
    __all__ = ["ActivityStore"]

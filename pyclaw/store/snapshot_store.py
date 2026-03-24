"""Store interface re-export — UsageSnapshotStore."""
try:
    from pyclaw.store.protocols import UsageSnapshotStore
    __all__ = ["UsageSnapshotStore"]
except ImportError:
    UsageSnapshotStore = None
    __all__ = ["UsageSnapshotStore"]

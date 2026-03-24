"""Store interface re-export — HeartbeatStore."""
try:
    from pyclaw.store.protocols import HeartbeatStore
    __all__ = ["HeartbeatStore"]
except ImportError:
    HeartbeatStore = None
    __all__ = ["HeartbeatStore"]

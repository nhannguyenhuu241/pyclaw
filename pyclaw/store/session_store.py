"""Store interface re-export — SessionStore."""
try:
    from pyclaw.store.protocols import SessionStore
    __all__ = ["SessionStore"]
except ImportError:
    SessionStore = None
    __all__ = ["SessionStore"]

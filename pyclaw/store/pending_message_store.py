"""Store interface re-export — PendingMessageStore."""
try:
    from pyclaw.store.protocols import PendingMessageStore
    __all__ = ["PendingMessageStore"]
except ImportError:
    PendingMessageStore = None
    __all__ = ["PendingMessageStore"]

"""Store interface re-export — ContactStore."""
try:
    from pyclaw.store.protocols import ContactStore
    __all__ = ["ContactStore"]
except ImportError:
    ContactStore = None
    __all__ = ["ContactStore"]

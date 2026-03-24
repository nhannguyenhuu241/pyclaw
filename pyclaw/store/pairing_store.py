"""Store interface re-export — PairingStore."""
try:
    from pyclaw.store.protocols import PairingStore
    __all__ = ["PairingStore"]
except ImportError:
    PairingStore = None
    __all__ = ["PairingStore"]

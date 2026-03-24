"""Store interface re-export — APIKeyStore."""
try:
    from pyclaw.store.protocols import APIKeyStore
    __all__ = ["APIKeyStore"]
except ImportError:
    APIKeyStore = None
    __all__ = ["APIKeyStore"]

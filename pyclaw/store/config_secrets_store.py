"""Store interface re-export — ConfigSecretStore."""
try:
    from pyclaw.store.protocols import ConfigSecretStore
    __all__ = ["ConfigSecretStore"]
except ImportError:
    ConfigSecretStore = None
    __all__ = ["ConfigSecretStore"]

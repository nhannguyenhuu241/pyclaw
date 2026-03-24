"""Store interface re-export — TeamStore."""
try:
    from pyclaw.store.protocols import TeamStore
    __all__ = ["TeamStore"]
except ImportError:
    TeamStore = None
    __all__ = ["TeamStore"]

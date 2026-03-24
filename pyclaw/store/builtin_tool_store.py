"""Store interface re-export — BuiltinToolStore."""
try:
    from pyclaw.store.protocols import BuiltinToolStore
    __all__ = ["BuiltinToolStore"]
except ImportError:
    BuiltinToolStore = None
    __all__ = ["BuiltinToolStore"]

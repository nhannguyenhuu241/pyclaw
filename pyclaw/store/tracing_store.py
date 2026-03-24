"""Store interface re-export — TraceStore."""
try:
    from pyclaw.store.protocols import TraceStore
    __all__ = ["TraceStore"]
except ImportError:
    TraceStore = None
    __all__ = ["TraceStore"]

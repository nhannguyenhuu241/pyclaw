"""Store interface re-export — MCPServerStore."""
try:
    from pyclaw.store.protocols import MCPServerStore
    __all__ = ["MCPServerStore"]
except ImportError:
    MCPServerStore = None
    __all__ = ["MCPServerStore"]

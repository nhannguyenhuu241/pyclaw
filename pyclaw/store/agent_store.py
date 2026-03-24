"""Store interface re-export — AgentStore."""
try:
    from pyclaw.store.protocols import AgentStore
    __all__ = ["AgentStore"]
except ImportError:
    AgentStore = None
    __all__ = ["AgentStore"]

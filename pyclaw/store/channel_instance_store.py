"""Store interface re-export — ChannelInstanceStore."""
try:
    from pyclaw.store.protocols import ChannelInstanceStore
    __all__ = ["ChannelInstanceStore"]
except ImportError:
    ChannelInstanceStore = None
    __all__ = ["ChannelInstanceStore"]

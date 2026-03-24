"""Store interface re-export — LLMProviderStore."""
try:
    from pyclaw.store.protocols import LLMProviderStore
    __all__ = ["LLMProviderStore"]
except ImportError:
    LLMProviderStore = None
    __all__ = ["LLMProviderStore"]

"""Store interface re-export — SecureCLIStore."""
try:
    from pyclaw.store.protocols import SecureCLIStore
    __all__ = ["SecureCLIStore"]
except ImportError:
    SecureCLIStore = None
    __all__ = ["SecureCLIStore"]

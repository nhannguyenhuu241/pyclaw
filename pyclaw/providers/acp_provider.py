"""ACP (Agent Client Protocol) provider — subprocess-based agent orchestration.

Re-exports from codex.py which implements the subprocess provider pattern.
"""
from pyclaw.providers.codex import CodexProvider
ACPProvider = CodexProvider
__all__ = ["ACPProvider"]

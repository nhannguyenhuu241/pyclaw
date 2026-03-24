"""Context file interceptor re-export."""
from pyclaw.agent.context_interceptor import inject_context_files, load_context_files
ContextFileInterceptor = inject_context_files
__all__ = ["ContextFileInterceptor", "inject_context_files", "load_context_files"]

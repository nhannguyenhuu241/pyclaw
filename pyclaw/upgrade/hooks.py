"""Upgrade hooks re-export."""
from pyclaw.upgrade.data_hooks import register_hook, run_hooks_for_version

__all__ = ["register_hook", "run_hooks_for_version"]

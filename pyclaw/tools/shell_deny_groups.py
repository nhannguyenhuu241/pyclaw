"""Shell deny group exports — re-export from shell_policy."""
from pyclaw.tools.shell_policy import AGGRESSIVE_POLICY, MEDIUM_POLICY

# Expose deny group lists as top-level names for compatibility
CORE_DENY = MEDIUM_POLICY.core_deny
MEDIUM_DENY = MEDIUM_POLICY.medium_deny
AGGRESSIVE_DENY = AGGRESSIVE_POLICY.aggressive_deny

__all__ = ["CORE_DENY", "MEDIUM_DENY", "AGGRESSIVE_DENY"]

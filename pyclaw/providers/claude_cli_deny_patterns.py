"""Claude CLI shell deny pattern configuration."""
from pyclaw.tools.shell_policy import MEDIUM_POLICY, AGGRESSIVE_POLICY
DEFAULT_DENY_PATTERNS = MEDIUM_POLICY.medium_deny
__all__ = ["DEFAULT_DENY_PATTERNS"]

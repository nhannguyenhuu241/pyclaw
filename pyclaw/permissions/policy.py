"""RBAC policy engine.

GoClaw uses a 5-layer permission system:
  1. Gateway Auth (token/password, scopes: admin/read/write/approvals/pairing)
  2. Global Tool Policy
  3. Per-Agent Policy
  4. Per-Channel/Group Policy
  5. Owner-Only Tools

This module handles layer 1 + 5.
"""
from __future__ import annotations

from typing import Iterable

# ── Roles ─────────────────────────────────────────────────────────────────────

Role = str

ROLE_ADMIN = "admin"
ROLE_OPERATOR = "operator"
ROLE_VIEWER = "viewer"

_ROLE_RANK: dict[Role, int] = {
    ROLE_ADMIN: 3,
    ROLE_OPERATOR: 2,
    ROLE_VIEWER: 1,
}

# ── Scopes ────────────────────────────────────────────────────────────────────

Scope = str

SCOPE_ADMIN = "operator.admin"
SCOPE_READ = "operator.read"
SCOPE_WRITE = "operator.write"
SCOPE_APPROVALS = "operator.approvals"
SCOPE_PAIRING = "operator.pairing"
SCOPE_PROVISION = "operator.provision"

ALL_SCOPES: frozenset[Scope] = frozenset({
    SCOPE_ADMIN, SCOPE_READ, SCOPE_WRITE,
    SCOPE_APPROVALS, SCOPE_PAIRING, SCOPE_PROVISION,
})


def valid_scope(s: str) -> bool:
    return s in ALL_SCOPES


# ── Method requirements ────────────────────────────────────────────────────────

# Methods that require at minimum "operator" role
_OPERATOR_METHODS = frozenset({
    "agents.create", "agents.update", "agents.delete",
    "sessions.delete",
    "skills.create", "skills.update", "skills.delete",
    "cron.create", "cron.update", "cron.delete",
    "config.set",
})

# Methods that require "admin" role
_ADMIN_METHODS = frozenset({
    "admin.users", "admin.tokens", "admin.migrate",
    "pairing.create", "pairing.delete",
})


# ── Policy Engine ─────────────────────────────────────────────────────────────

class PolicyEngine:
    """Evaluates permissions for gateway method access.

    Args:
        owner_ids: Set of sender IDs considered "owner" (bypass all restrictions).
    """

    def __init__(self, owner_ids: Iterable[str] = ()) -> None:
        self._owner_ids: frozenset[str] = frozenset(owner_ids)

    def is_owner(self, user_id: str) -> bool:
        return user_id in self._owner_ids

    def role_rank(self, role: Role) -> int:
        return _ROLE_RANK.get(role, 0)

    def has_role(self, user_role: Role, required: Role) -> bool:
        return self.role_rank(user_role) >= self.role_rank(required)

    def can_access_method(self, user_id: str, role: Role, method: str) -> tuple[bool, str]:
        """Check if user can access a WS/RPC method.

        Returns:
            (allowed: bool, reason: str)
        """
        if self.is_owner(user_id):
            return True, ""

        if method in _ADMIN_METHODS:
            if not self.has_role(role, ROLE_ADMIN):
                return False, f"method '{method}' requires admin role"

        if method in _OPERATOR_METHODS:
            if not self.has_role(role, ROLE_OPERATOR):
                return False, f"method '{method}' requires operator role"

        return True, ""

    def check_scope(self, scopes: list[Scope], required: Scope) -> bool:
        """Return True if required scope is in the provided scopes list."""
        if SCOPE_ADMIN in scopes:
            return True  # admin scope grants all
        return required in scopes

    def filter_allowed_tools(
        self,
        tool_names: list[str],
        allow_list: list[str],
        deny_list: list[str],
    ) -> list[str]:
        """Apply tool allow/deny policy. Empty allow_list = all allowed."""
        if deny_list:
            tool_names = [t for t in tool_names if t not in deny_list]
        if allow_list:
            tool_names = [t for t in tool_names if t in allow_list]
        return tool_names

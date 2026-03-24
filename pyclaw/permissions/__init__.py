"""Permissions — RBAC policy engine.

Mirrors Go's internal/permissions/policy.go.
Roles: admin > operator > viewer
Scopes: admin, read, write, approvals, pairing, provision
"""
from pyclaw.permissions.policy import (
    Role, Scope, PolicyEngine,
    ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER,
    SCOPE_ADMIN, SCOPE_READ, SCOPE_WRITE, SCOPE_APPROVALS, SCOPE_PAIRING, SCOPE_PROVISION,
    ALL_SCOPES, valid_scope,
)

__all__ = [
    "Role", "Scope", "PolicyEngine",
    "ROLE_ADMIN", "ROLE_OPERATOR", "ROLE_VIEWER",
    "SCOPE_ADMIN", "SCOPE_READ", "SCOPE_WRITE", "SCOPE_APPROVALS",
    "SCOPE_PAIRING", "SCOPE_PROVISION", "ALL_SCOPES", "valid_scope",
]

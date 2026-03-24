"""i18n — message catalog with T() translation function.

Mirrors Go's internal/i18n package.
Usage:
    from pyclaw.i18n import T
    msg = T("en", "error.not_found", "agent", "my-agent")
"""
from pyclaw.i18n.catalog import T, get_catalog, register

__all__ = ["T", "get_catalog", "register"]

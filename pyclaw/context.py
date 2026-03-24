"""Request context propagation via contextvars.

Mirrors Go's store.WithUserID(ctx), store.WithAgentID(ctx), etc.
"""
from contextvars import ContextVar
from typing import Optional
from uuid import UUID

_user_id: ContextVar[str] = ContextVar("user_id", default="")
_agent_id: ContextVar[str] = ContextVar("agent_id", default="")
_tenant_id: ContextVar[Optional[UUID]] = ContextVar("tenant_id", default=None)
_locale: ContextVar[str] = ContextVar("locale", default="en")
_is_cross_tenant: ContextVar[bool] = ContextVar("is_cross_tenant", default=False)


def set_user_id(uid: str) -> None:
    _user_id.set(uid)


def get_user_id() -> str:
    return _user_id.get()


def set_agent_id(aid: str) -> None:
    _agent_id.set(aid)


def get_agent_id() -> str:
    return _agent_id.get()


def set_tenant_id(tid: Optional[UUID]) -> None:
    _tenant_id.set(tid)


def get_tenant_id() -> Optional[UUID]:
    return _tenant_id.get()


def set_locale(locale: str) -> None:
    _locale.set(locale or "en")


def get_locale() -> str:
    return _locale.get()


def set_cross_tenant(value: bool) -> None:
    _is_cross_tenant.set(value)


def is_cross_tenant() -> bool:
    return _is_cross_tenant.get()

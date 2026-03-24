"""Store context keys and helpers — mirrors Go internal/store/context.go."""
from __future__ import annotations
from contextvars import ContextVar
from typing import Optional
from uuid import UUID

# ContextVar equivalents for Go's context keys
_user_id: ContextVar[str] = ContextVar("goclaw_user_id", default="")
_agent_id: ContextVar[str] = ContextVar("goclaw_agent_id", default="")
_agent_type: ContextVar[str] = ContextVar("goclaw_agent_type", default="open")
_sender_id: ContextVar[str] = ContextVar("goclaw_sender_id", default="")
_locale: ContextVar[str] = ContextVar("goclaw_locale", default="en")
_tenant_id: ContextVar[Optional[UUID]] = ContextVar("goclaw_tenant_id", default=None)
_tenant_slug: ContextVar[str] = ContextVar("goclaw_tenant_slug", default="")
_cross_tenant: ContextVar[bool] = ContextVar("goclaw_cross_tenant", default=False)
_shared_memory: ContextVar[bool] = ContextVar("goclaw_shared_memory", default=False)
_shared_kg: ContextVar[bool] = ContextVar("goclaw_shared_kg", default=False)

MASTER_TENANT_ID = UUID("0193a5b0-7000-7000-8000-000000000001")


def get_user_id() -> str: return _user_id.get()
def set_user_id(v: str): return _user_id.set(v)

def get_agent_id() -> str: return _agent_id.get()
def set_agent_id(v: str): return _agent_id.set(v)

def get_agent_type() -> str: return _agent_type.get()
def set_agent_type(v: str): return _agent_type.set(v)

def get_locale() -> str: return _locale.get()
def set_locale(v: str): return _locale.set(v)

def get_tenant_id() -> Optional[UUID]: return _tenant_id.get()
def set_tenant_id(v: UUID): return _tenant_id.set(v)

def get_tenant_slug() -> str: return _tenant_slug.get()
def set_tenant_slug(v: str): return _tenant_slug.set(v)

def is_cross_tenant() -> bool: return _cross_tenant.get()
def set_cross_tenant(v: bool): return _cross_tenant.set(v)

def is_shared_memory() -> bool: return _shared_memory.get()
def is_shared_kg() -> bool: return _shared_kg.get()

def locale_from_context() -> str: return get_locale()
def user_id_from_context() -> str: return get_user_id()
def tenant_id_from_context() -> Optional[UUID]: return get_tenant_id() or MASTER_TENANT_ID

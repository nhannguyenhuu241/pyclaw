"""Tracing context propagation."""
from contextvars import ContextVar
from typing import Optional

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")
_collector: ContextVar[Optional[object]] = ContextVar("trace_collector", default=None)

def get_trace_id() -> str: return _trace_id.get()
def set_trace_id(v: str): return _trace_id.set(v)

def get_collector(): return _collector.get()
def set_collector(v): return _collector.set(v)

"""Tracing — OpenTelemetry integration (optional).

Mirrors Go's internal/tracing/ (build-tag gated).
Set GOCLAW_OTEL_ENDPOINT to enable OpenTelemetry export.
"""
from pyclaw.tracing.otel import setup_tracing, get_tracer, trace_span

__all__ = ["setup_tracing", "get_tracer", "trace_span"]

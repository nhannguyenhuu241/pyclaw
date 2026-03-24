"""OpenTelemetry setup. No-ops gracefully when opentelemetry-sdk is not installed."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tracing")

_tracer = None
_enabled = False


def setup_tracing(service_name: str = "pyclaw") -> bool:
    """Initialize OTel tracing. Returns True if enabled."""
    global _tracer, _enabled

    endpoint = os.environ.get("GOCLAW_OTEL_ENDPOINT", "")
    if not endpoint:
        logger.debug("tracing.disabled", reason="GOCLAW_OTEL_ENDPOINT not set")
        return False

    try:
        from opentelemetry import trace  # type: ignore
        from opentelemetry.sdk.trace import TracerProvider  # type: ignore
        from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter  # type: ignore
        from opentelemetry.sdk.resources import Resource  # type: ignore

        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        _tracer = trace.get_tracer(service_name)
        _enabled = True
        logger.info("tracing.enabled", endpoint=endpoint, service=service_name)
        return True
    except ImportError:
        logger.debug("tracing.disabled", reason="opentelemetry-sdk not installed")
        return False
    except Exception as exc:
        logger.warning("tracing.setup_failed", error=str(exc))
        return False


def get_tracer():
    return _tracer


@asynccontextmanager
async def trace_span(name: str, attributes: Optional[dict] = None):
    """Async context manager for creating spans. No-ops if tracing disabled."""
    if not _enabled or not _tracer:
        yield None
        return

    with _tracer.start_as_current_span(name) as span:
        if attributes:
            for k, v in attributes.items():
                span.set_attribute(k, str(v))
        yield span

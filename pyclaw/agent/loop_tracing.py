"""Agent loop tracing — emit LLM call spans to trace collector.

Mirrors Go internal/agent/loop_tracing.go (simplified).
Spans are collected in-memory for a single agent run; callers may forward
them to an OTel exporter or the pyclaw tracing store.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.agent.loop_tracing")


@dataclass
class LLMSpan:
    """A single LLM call span."""

    span_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: str = ""
    name: str = ""
    model: str = ""
    provider: str = ""
    start_time: float = field(default_factory=time.monotonic)
    end_time: Optional[float] = None
    input_tokens: int = 0
    output_tokens: int = 0
    status: str = "running"  # "running" | "ok" | "error"
    error: str = ""

    def finish(self, status: str = "ok", error: str = "") -> None:
        """Mark span as finished, recording end timestamp and final status."""
        self.end_time = time.monotonic()
        self.status = status
        self.error = error

    @property
    def duration_ms(self) -> float:
        """Elapsed time in milliseconds, or 0 if not yet finished."""
        if self.end_time is not None:
            return (self.end_time - self.start_time) * 1000
        return 0.0

    def to_dict(self) -> dict:
        return {
            "span_id": self.span_id,
            "trace_id": self.trace_id,
            "name": self.name,
            "model": self.model,
            "provider": self.provider,
            "duration_ms": self.duration_ms,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "status": self.status,
            "error": self.error,
        }


class LoopTracer:
    """Collects LLM call spans for a single agent run.

    Usage::

        tracer = LoopTracer(run_id, agent_id, session_key)
        span = tracer.start_llm_span("think", model="gpt-4o", provider="openai")
        # ... LLM call ...
        tracer.finish_span(span, input_tokens=500, output_tokens=120)
    """

    def __init__(self, run_id: str, agent_id: str, session_key: str) -> None:
        self.run_id = run_id
        self.agent_id = agent_id
        self.session_key = session_key
        self._spans: list[LLMSpan] = []

    # ── span lifecycle ────────────────────────────────────────────────────────

    def start_llm_span(
        self,
        name: str,
        model: str,
        provider: str,
    ) -> LLMSpan:
        """Create and register a new in-flight span."""
        span = LLMSpan(
            trace_id=self.run_id,
            name=name,
            model=model,
            provider=provider,
        )
        self._spans.append(span)
        logger.debug(
            "loop_tracing.span_started",
            span_id=span.span_id,
            name=name,
            model=model,
        )
        return span

    def finish_span(
        self,
        span: LLMSpan,
        input_tokens: int = 0,
        output_tokens: int = 0,
        error: str = "",
    ) -> None:
        """Finish a span and record token counts."""
        span.input_tokens = input_tokens
        span.output_tokens = output_tokens
        status = "error" if error else "ok"
        span.finish(status=status, error=error)
        logger.debug(
            "loop_tracing.span_finished",
            span_id=span.span_id,
            duration_ms=span.duration_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            status=status,
        )

    # ── aggregation helpers ───────────────────────────────────────────────────

    def all_spans(self) -> list[LLMSpan]:
        """Return a copy of all recorded spans."""
        return list(self._spans)

    def total_tokens(self) -> tuple[int, int]:
        """Return (total_input_tokens, total_output_tokens) across all spans."""
        in_total = sum(s.input_tokens for s in self._spans)
        out_total = sum(s.output_tokens for s in self._spans)
        return in_total, out_total

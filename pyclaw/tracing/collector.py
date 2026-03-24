"""Trace collector — aggregates spans from agent runs."""
from __future__ import annotations
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("pyclaw.tracing.collector")


@dataclass
class Span:
    id: str = ""
    trace_id: str = ""
    name: str = ""
    span_type: str = ""
    start_time: float = field(default_factory=time.monotonic)
    end_time: Optional[float] = None
    status: str = "running"
    model: str = ""
    provider: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    error: str = ""

    @property
    def duration_ms(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time) * 1000
        return 0.0


class TraceCollector:
    """Collects spans from agent runs for tracing."""

    def __init__(self, preview_max_len: int = 200) -> None:
        self._preview_max_len = preview_max_len
        self._spans: list[Span] = []

    def preview_max_len(self) -> int:
        return self._preview_max_len

    def add_span(self, span: Span) -> None:
        self._spans.append(span)

    def all_spans(self) -> list[Span]:
        return list(self._spans)

    def total_tokens(self) -> tuple[int, int]:
        inp = sum(s.input_tokens for s in self._spans)
        out = sum(s.output_tokens for s in self._spans)
        return inp, out

    async def flush(self) -> None:
        """Flush spans to storage (no-op in base implementation)."""
        pass

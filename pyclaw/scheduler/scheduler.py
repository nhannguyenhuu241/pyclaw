"""Lane-based async scheduler with per-session serial execution.

Mirrors Go's internal/scheduler/scheduler.go + queue.go.

Key invariants:
  1. Only ONE run executes per session at a time (serial guarantee).
  2. Each lane has bounded concurrency (asyncio.Semaphore in Lane).
  3. Graceful shutdown: mark_draining rejects new submits; active runs finish.
  4. _sessions is capped at MAX_SESSIONS to prevent unbounded memory growth.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from pyclaw.logging_config import get_logger
from pyclaw.scheduler.lanes import LANE_MAIN, LaneConfig, LaneManager, LaneStats, default_lanes
from pyclaw.scheduler.errors import ErrGatewayDraining, ErrQueueFull

logger = get_logger("pyclaw.scheduler")

MAX_SESSIONS = 50_000  # cap session map to prevent memory leak

# RunFunc is an async callable: (session_key, request) -> Any
RunFunc = Callable[[str, Any], Awaitable[Any]]


@dataclass
class RunOutcome:
    result: Any = None
    error: Optional[Exception] = None

    @property
    def ok(self) -> bool:
        return self.error is None


class _SessionQueue:
    """Serializes runs for a single session using asyncio.Lock."""

    def __init__(self, session_key: str, lane_name: str) -> None:
        self.session_key = session_key
        self.lane_name = lane_name
        self._lock = asyncio.Lock()
        self._active_task: Optional[asyncio.Task] = None

    def is_active(self) -> bool:
        return self._active_task is not None and not self._active_task.done()

    def cancel(self) -> bool:
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
            return True
        return False


class Scheduler:
    """Top-level coordinator: lane routing + session serialization.

    Usage::

        async def my_run_fn(session_key: str, req: Any) -> Any:
            ...

        sched = Scheduler(run_fn=my_run_fn)
        outcome_future = await sched.schedule("main", session_key, request)
        outcome = await outcome_future
    """

    def __init__(
        self,
        run_fn: RunFunc,
        lane_configs: list[LaneConfig] | None = None,
    ) -> None:
        self._run_fn = run_fn
        self._lanes = LaneManager(lane_configs or default_lanes())
        self._sessions: dict[str, _SessionQueue] = {}
        self._lock = asyncio.Lock()
        self._draining = False

    def mark_draining(self) -> None:
        """Signal shutdown — new requests rejected, active runs finish."""
        self._draining = True
        logger.info("scheduler.draining")

    async def schedule(
        self,
        lane: str,
        session_key: str,
        request: Any,
    ) -> asyncio.Future:
        """Submit request to lane+session. Returns a Future resolved with RunOutcome."""
        if self._draining:
            loop = asyncio.get_running_loop()
            fut: asyncio.Future = loop.create_future()
            fut.set_result(RunOutcome(error=ErrGatewayDraining("gateway is shutting down, please retry shortly")))
            return fut

        sq = await self._get_or_create_session(session_key, lane)
        loop = asyncio.get_running_loop()
        fut = loop.create_future()

        lane_obj = self._lanes.get(lane)

        async def _execute() -> None:
            """Runs INSIDE the lane semaphore — serial per session via lock."""
            async with sq._lock:
                try:
                    result = await self._run_fn(session_key, request)
                    if not fut.done():
                        fut.set_result(RunOutcome(result=result))
                except asyncio.CancelledError:
                    if not fut.done():
                        fut.set_result(RunOutcome(error=asyncio.CancelledError()))
                    raise
                except Exception as exc:
                    if not fut.done():
                        fut.set_result(RunOutcome(error=exc))

        # Create task that submits _execute to the lane (semaphore enforced)
        async def _submit_to_lane() -> None:
            await lane_obj.submit(_execute)

        task = asyncio.create_task(_submit_to_lane(), name=f"run-{session_key}")
        sq._active_task = task
        return fut

    async def _get_or_create_session(self, session_key: str, lane: str) -> _SessionQueue:
        async with self._lock:
            if session_key not in self._sessions:
                if len(self._sessions) >= MAX_SESSIONS:
                    # Evict oldest idle session to prevent memory leak
                    idle = next(
                        (k for k, v in self._sessions.items() if not v.is_active()),
                        None,
                    )
                    if idle:
                        del self._sessions[idle]
                self._sessions[session_key] = _SessionQueue(session_key, lane)
                logger.debug("scheduler.session_created", session=session_key, lane=lane)
            return self._sessions[session_key]

    def cancel_session(self, session_key: str) -> bool:
        sq = self._sessions.get(session_key)
        if not sq:
            return False
        return sq.cancel()

    def is_session_active(self, session_key: str) -> bool:
        sq = self._sessions.get(session_key)
        return sq.is_active() if sq else False

    def has_active_sessions_for_agent(self, agent_id: str) -> bool:
        prefix = f"agent:{agent_id}:"
        return any(
            key.startswith(prefix) and sq.is_active()
            for key, sq in self._sessions.items()
        )

    def stop(self) -> None:
        self.mark_draining()
        self._lanes.stop_all()

    def lane_stats(self) -> list[LaneStats]:
        return self._lanes.all_stats()


# ── Global singleton ──────────────────────────────────────────────────────────

_scheduler: Scheduler | None = None


def get_scheduler() -> Scheduler | None:
    return _scheduler


def init_scheduler(run_fn: RunFunc, lane_configs: list[LaneConfig] | None = None) -> Scheduler:
    global _scheduler
    _scheduler = Scheduler(run_fn=run_fn, lane_configs=lane_configs)
    return _scheduler

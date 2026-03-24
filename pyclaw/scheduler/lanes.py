"""Lane-based concurrency control.

Each lane is a named asyncio.Semaphore with bounded concurrency.
Mirrors Go's internal/scheduler/lanes.go.

Lane names:
    main      – interactive WS chat (default: 30)
    subagent  – sub-agent delegation (default: 50)
    team      – team/delegate runs  (default: 100)
    cron      – scheduled cron jobs (default: 30)
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass


# ── Constants ─────────────────────────────────────────────────────────────────

LANE_MAIN = "main"
LANE_SUBAGENT = "subagent"
LANE_TEAM = "team"
LANE_CRON = "cron"


# ── Models ────────────────────────────────────────────────────────────────────

@dataclass
class LaneConfig:
    name: str
    concurrency: int


@dataclass
class LaneStats:
    name: str
    concurrency: int
    active: int
    pending: int


# ── Lane ──────────────────────────────────────────────────────────────────────

class Lane:
    """Named async lane — bounded concurrency via asyncio.Semaphore."""

    def __init__(self, name: str, concurrency: int) -> None:
        self.name = name
        self.concurrency = max(1, concurrency)
        self._sem = asyncio.Semaphore(self.concurrency)
        self._active = 0
        self._pending = 0
        self._lock = asyncio.Lock()
        self._stopped = False

    async def submit(self, fn) -> None:
        """Acquire a slot and run fn (async callable) within it.

        Counters are updated correctly:
          _pending increments before semaphore wait; decrements on acquisition.
          _active increments on acquisition; decrements after completion.
        This avoids double-decrement regardless of where the exception fires.
        """
        if self._stopped:
            raise RuntimeError(f"lane '{self.name}' is stopped")

        async with self._lock:
            self._pending += 1

        # Wait for semaphore — if cancelled/errored here, only undo pending
        acquired = False
        try:
            await self._sem.acquire()
            acquired = True
        except BaseException:
            async with self._lock:
                self._pending -= 1
            raise

        # Slot acquired — swap pending → active
        async with self._lock:
            self._pending -= 1
            self._active += 1
        try:
            await fn()
        finally:
            async with self._lock:
                self._active -= 1
            self._sem.release()

    def stop(self) -> None:
        self._stopped = True

    def stats(self) -> LaneStats:
        return LaneStats(
            name=self.name,
            concurrency=self.concurrency,
            active=self._active,
            pending=self._pending,
        )


# ── LaneManager ───────────────────────────────────────────────────────────────

class LaneManager:
    """Manages named lanes."""

    def __init__(self, configs: list[LaneConfig]) -> None:
        self._lanes: dict[str, Lane] = {}
        for cfg in configs:
            self._lanes[cfg.name] = Lane(cfg.name, cfg.concurrency)

    def get(self, name: str) -> Lane:
        """Return lane by name; fall back to main."""
        return self._lanes.get(name) or self._lanes.get(LANE_MAIN) or next(iter(self._lanes.values()))

    def get_or_create(self, name: str, concurrency: int = 10) -> Lane:
        if name not in self._lanes:
            self._lanes[name] = Lane(name, concurrency)
        return self._lanes[name]

    def stop_all(self) -> None:
        for lane in self._lanes.values():
            lane.stop()

    def all_stats(self) -> list[LaneStats]:
        return [lane.stats() for lane in self._lanes.values()]


# ── Defaults ──────────────────────────────────────────────────────────────────

def _lane_env(key: str, default: int) -> int:
    val = os.environ.get(key, "")
    if val.isdigit():
        n = int(val)
        if n > 0:
            return n
    return default


def default_lanes() -> list[LaneConfig]:
    return [
        LaneConfig(LANE_MAIN,     _lane_env("GOCLAW_LANE_MAIN",     30)),
        LaneConfig(LANE_SUBAGENT, _lane_env("GOCLAW_LANE_SUBAGENT", 50)),
        LaneConfig(LANE_TEAM,     _lane_env("GOCLAW_LANE_TEAM",    100)),
        LaneConfig(LANE_CRON,     _lane_env("GOCLAW_LANE_CRON",     30)),
    ]

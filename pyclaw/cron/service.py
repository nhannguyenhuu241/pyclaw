"""Cron service — scan cron_jobs table, fire due jobs via agent loop.

Mirrors Go's internal/cron/service_execution.go.

Algorithm (tick every TICK_SECONDS):
  1. scan_due()  → jobs where next_run_at <= now AND enabled
  2. For each job: submit to scheduler cron lane → agent loop
  3. update_next_run() with croniter-computed next fire time
  4. Log execution to cron_run_logs table (if present)

Dependencies (optional at import; fail gracefully):
  - croniter  — pip install croniter
"""
from __future__ import annotations

import asyncio
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.cron")

TICK_SECONDS = 15  # check for due jobs every N seconds


def _compute_next_run(schedule: str, tz: Optional[str] = None) -> Optional[datetime]:
    """Compute next run time using croniter. Returns None on error."""
    try:
        from croniter import croniter  # type: ignore
        import pytz  # type: ignore
        base = datetime.now(timezone.utc)
        if tz:
            try:
                base = base.astimezone(pytz.timezone(tz))
            except Exception:
                pass
        it = croniter(schedule, base)
        nxt = it.get_next(datetime)
        if nxt.tzinfo is None:
            nxt = nxt.replace(tzinfo=timezone.utc)
        return nxt
    except ImportError:
        logger.warning("cron.croniter_missing", hint="pip install croniter")
        return None
    except Exception as exc:
        logger.warning("cron.next_run_error", schedule=schedule, error=str(exc))
        return None


class CronService:
    """Background task that fires cron jobs on schedule.

    Args:
        pool: asyncpg connection pool.
        job_handler: async callable(job) that executes a cron job run.
                     Signature: async (job: CronJob) -> None
    """

    def __init__(self, pool: Any, job_handler: Callable) -> None:
        self._pool = pool
        self._job_handler = job_handler
        self._task: Optional[asyncio.Task] = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="cron-service")
        logger.info("cron.started", tick_seconds=TICK_SECONDS)

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("cron.stopped")

    # ── Main loop ─────────────────────────────────────────────────────────────

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._tick()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("cron.tick_error", error=str(exc))
            await asyncio.sleep(TICK_SECONDS)

    async def _tick(self) -> None:
        from pyclaw.store.pg.cron import PGCronStore
        store = PGCronStore(self._pool)
        now = datetime.now(timezone.utc)
        due = await store.scan_due(now)
        if not due:
            return

        logger.info("cron.tick", due_count=len(due))

        for job in due:
            # Compute next run immediately (before execution) so it's never missed
            next_run = _compute_next_run(job.schedule, job.timezone)
            await store.update_next_run(job.id, now, next_run)

            # Fire job in background — don't block tick
            asyncio.create_task(
                self._fire_job(job, now),
                name=f"cron-job-{job.id}",
            )

    async def _fire_job(self, job: Any, fired_at: datetime) -> None:
        run_id = str(uuid.uuid4())
        logger.info("cron.job_fired",
                    job_id=str(job.id), job_name=job.name, run_id=run_id)
        try:
            await self._job_handler(job)
            await self._log_run(job.id, run_id, fired_at, "success", "")
        except asyncio.CancelledError:
            await self._log_run(job.id, run_id, fired_at, "cancelled", "")
            raise
        except Exception as exc:
            tb = traceback.format_exc()
            logger.error("cron.job_failed",
                         job_id=str(job.id), run_id=run_id, error=str(exc))
            await self._log_run(job.id, run_id, fired_at, "error", str(exc))

    async def _log_run(
        self,
        job_id: Any,
        run_id: str,
        fired_at: datetime,
        status: str,
        error: str,
    ) -> None:
        """Insert to cron_run_logs if table exists. Fail silently."""
        try:
            now = datetime.now(timezone.utc)
            await self._pool.execute(
                """
                INSERT INTO cron_run_logs
                    (id, cron_job_id, run_id, status, error, fired_at, finished_at)
                VALUES
                    ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT DO NOTHING
                """,
                uuid.uuid4(), job_id, run_id, status, error, fired_at, now,
            )
        except Exception:
            pass  # table may not exist in all environments


# ── Default job handler ───────────────────────────────────────────────────────

def make_default_job_handler(pool: Any, encryption_key: str):
    """Build a cron job handler that runs the agent loop (same as chat.send)."""
    async def handle_job(job: Any) -> None:
        from pyclaw.store.pg.agents import PGAgentStore
        from pyclaw.providers.factory import ProviderFactory
        from pyclaw.agent.loop import AgentLoop, LoopConfig
        from pyclaw.agent.history import SessionHistory
        from pyclaw.agent.types import RunRequest
        from pyclaw.tools.builtin import build_default_registry

        agent_store = PGAgentStore(pool)
        agent = await agent_store.get_by_id(job.agent_id)
        if not agent:
            raise ValueError(f"agent {job.agent_id} not found")

        factory = ProviderFactory(pool, encryption_key)
        provider = await factory.get(agent.provider)
        if not provider:
            raise ValueError(f"provider '{agent.provider}' not configured")

        tool_registry = build_default_registry(
            workspace=agent.workspace or ".",
            restrict_to_workspace=agent.restrict_to_workspace,
        )
        sess_key = f"cron:{job.id}:{job.agent_id}"
        loop_cfg = LoopConfig(
            agent_id=agent.agent_key,
            agent_uuid=agent.id,
            agent_type=agent.agent_type or "open",
            provider=provider,
            model=agent.model,
            context_window=agent.context_window or 200000,
            workspace=agent.workspace or ".",
            tool_registry=tool_registry,
            session_history=SessionHistory(pool),
        )
        loop = AgentLoop(loop_cfg)
        run_req = RunRequest(
            session_key=sess_key,
            message=job.message or "(cron tick)",
            user_id=job.user_id or "",
            channel=job.channel or "cron",
            run_kind="cron",
        )
        await loop.run(run_req)

    return handle_job


# ── Global singleton ──────────────────────────────────────────────────────────

_service: Optional[CronService] = None


def get_cron_service() -> Optional[CronService]:
    return _service


def init_cron_service(pool: Any, job_handler: Callable) -> CronService:
    global _service
    _service = CronService(pool, job_handler)
    return _service

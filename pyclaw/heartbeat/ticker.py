"""Heartbeat ticker — background async loop for agent heartbeats.

Mirrors Go's internal/heartbeat/ticker.go.

Polls HeartbeatStore.list_due() every POLL_INTERVAL seconds.
For each due heartbeat:
  1. Check active hours (timezone-aware)
  2. Check scheduler not busy
  3. Run agent loop with heartbeat prompt
  4. Suppress if response contains HEARTBEAT_OK token
  5. Deliver to channel if not suppressed
  6. Update state (next_run_at, run_count)
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone, time as dt_time
from typing import Any, Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.heartbeat.ticker")

POLL_INTERVAL = 30   # seconds
HEARTBEAT_OK_TOKEN = "HEARTBEAT_OK"
_MAX_CONCURRENT = 5  # max concurrent heartbeat runs


@dataclass
class TickerConfig:
    heartbeat_store: Any = None
    agent_store: Any = None
    pool: Any = None
    encryption_key: str = ""
    scheduler: Any = None       # optional pyclaw Scheduler
    channel_manager: Any = None
    on_event: Optional[Callable] = None


class HeartbeatTicker:
    """Background ticker that runs due heartbeats concurrently."""

    def __init__(self, config: TickerConfig) -> None:
        self._cfg = config
        self._task: Optional[asyncio.Task] = None
        self._wake_queue: asyncio.Queue = asyncio.Queue()
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="heartbeat-ticker")
        logger.info("heartbeat.ticker.started", poll_interval=POLL_INTERVAL)

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("heartbeat.ticker.stopped")

    def wake(self, agent_id: str = "") -> None:
        """Signal ticker to check for due heartbeats immediately."""
        try:
            self._wake_queue.put_nowait(agent_id)
        except asyncio.QueueFull:
            pass

    # ── Main loop ─────────────────────────────────────────────────────────────

    async def _loop(self) -> None:
        while self._running:
            try:
                # Wait for either poll interval or wake signal
                try:
                    wake_signal = await asyncio.wait_for(
                        self._wake_queue.get(), timeout=POLL_INTERVAL
                    )
                    logger.debug("heartbeat.woken", agent=wake_signal)
                except asyncio.TimeoutError:
                    pass

                await self._run_due_heartbeats()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("heartbeat.loop_error", error=str(exc))

    async def _run_due_heartbeats(self) -> None:
        cfg = self._cfg
        if not cfg.heartbeat_store:
            return

        now = datetime.now(timezone.utc)
        try:
            due = await cfg.heartbeat_store.list_due(now)
        except Exception as exc:
            logger.warning("heartbeat.list_due_failed", error=str(exc))
            return

        if not due:
            return

        logger.info("heartbeat.due", count=len(due))
        sem = asyncio.Semaphore(_MAX_CONCURRENT)

        async def _run_with_limit(hb):
            async with sem:
                await self._run_one(hb)

        await asyncio.gather(*[_run_with_limit(hb) for hb in due], return_exceptions=True)

    async def _run_one(self, hb: Any) -> None:
        cfg = self._cfg

        # Check active hours
        if not self._is_within_active_hours(hb):
            logger.debug("heartbeat.outside_active_hours", agent=str(hb.agent_id))
            await self._update_state(hb, status="skipped_hours", suppress=True)
            return

        # Check if agent has active sessions (skip if busy)
        if cfg.scheduler and cfg.scheduler.has_active_sessions_for_agent(str(hb.agent_id)):
            logger.debug("heartbeat.agent_busy", agent=str(hb.agent_id))
            return

        # Load agent
        if not cfg.pool:
            return
        try:
            from pyclaw.store.pg.agents import PGAgentStore
            from pyclaw.providers.factory import ProviderFactory
            from pyclaw.agent.loop import AgentLoop, LoopConfig
            from pyclaw.agent.history import SessionHistory
            from pyclaw.agent.types import RunRequest
            from pyclaw.sessions.key import build_heartbeat_session_key

            agent_store = PGAgentStore(cfg.pool)
            agent = await agent_store.get_by_id(hb.agent_id)
            if not agent:
                logger.warning("heartbeat.agent_not_found", agent=str(hb.agent_id))
                return

            factory = ProviderFactory(cfg.pool, cfg.encryption_key)
            provider_name = str(hb.provider_id) if hb.provider_id else agent.provider
            provider = await factory.get(provider_name)
            if not provider:
                await self._update_state(hb, status="error", error="provider not found")
                return

            sess_key = build_heartbeat_session_key(agent.agent_key, hb.isolated_session)
            prompt = hb.prompt or f"[Heartbeat check] What needs attention now?"

            loop_cfg = LoopConfig(
                agent_id=agent.agent_key,
                agent_uuid=agent.id,
                agent_type=agent.agent_type or "open",
                provider=provider,
                model=hb.model or agent.model,
                context_window=agent.context_window or 200000,
                workspace=agent.workspace or ".",
                session_history=SessionHistory(cfg.pool) if not hb.isolated_session else None,
            )
            loop = AgentLoop(loop_cfg)
            run_req = RunRequest(
                session_key=sess_key,
                message=prompt,
                user_id=hb.chat_id or "",
                channel=hb.channel or "heartbeat",
                run_kind="heartbeat",
            )
            result = await loop.run(run_req)
            content = result.content

            # Check for HEARTBEAT_OK suppression
            suppressed = HEARTBEAT_OK_TOKEN in content
            if not suppressed and hb.channel and hb.chat_id:
                await self._deliver(hb, content)

            await self._update_state(
                hb,
                status="suppressed" if suppressed else "ok",
                suppress=suppressed,
            )
            logger.info("heartbeat.ran",
                        agent=agent.agent_key, suppressed=suppressed)
        except Exception as exc:
            logger.error("heartbeat.run_failed", agent=str(hb.agent_id), error=str(exc))
            await self._update_state(hb, status="error", error=str(exc))

    async def _deliver(self, hb: Any, content: str) -> None:
        """Deliver heartbeat response to configured channel."""
        cfg = self._cfg
        if not cfg.channel_manager or not hb.channel or not hb.chat_id:
            return
        try:
            from pyclaw.channels.protocol import OutboundMessage
            await cfg.channel_manager.send(OutboundMessage(
                channel=hb.channel,
                chat_id=hb.chat_id,
                text=content,
            ))
        except Exception as exc:
            logger.warning("heartbeat.deliver_failed", error=str(exc))

    async def _update_state(
        self, hb: Any,
        status: str = "ok",
        error: str = "",
        suppress: bool = False,
    ) -> None:
        if not self._cfg.heartbeat_store or not hb.id:
            return
        from datetime import timedelta
        next_run = datetime.now(timezone.utc) + timedelta(seconds=hb.interval_sec or 3600)
        try:
            await self._cfg.heartbeat_store.update_state(
                hb.id,
                next_run_at=next_run,
                status=status,
                error=error,
                run_count=(hb.run_count or 0) + 1,
                suppress_count=(hb.suppress_count or 0) + (1 if suppress else 0),
            )
        except Exception as exc:
            logger.warning("heartbeat.update_state_failed", error=str(exc))

    def _is_within_active_hours(self, hb: Any) -> bool:
        """Check if current time is within active_hours_start..active_hours_end (inclusive)."""
        start_h = hb.active_hours_start or 0
        end_h = hb.active_hours_end or 24
        if start_h == 0 and end_h == 24:
            return True  # always active

        try:
            import zoneinfo
            tz = zoneinfo.ZoneInfo(hb.timezone or "UTC")
            now = datetime.now(tz)
            current_h = now.hour
        except Exception:
            current_h = datetime.now(timezone.utc).hour

        if start_h <= end_h:
            return start_h <= current_h < end_h
        else:
            # Midnight wrap: e.g., 22..06
            return current_h >= start_h or current_h < end_h

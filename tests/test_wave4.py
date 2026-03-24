"""Wave 4 tests: scheduler lanes, cron next-run, channel manager, format converters."""
from __future__ import annotations

import asyncio
import re
import pytest

# ── Scheduler: Lane ────────────────────────────────────────────────────────────

from pyclaw.scheduler.lanes import Lane, LaneManager, LaneConfig, default_lanes, LANE_MAIN


class TestLane:
    @pytest.mark.asyncio
    async def test_submit_runs_fn(self):
        lane = Lane("test", 2)
        results = []

        async def work():
            results.append(1)

        await lane.submit(work)
        assert results == [1]

    @pytest.mark.asyncio
    async def test_bounded_concurrency(self):
        """At most N tasks run simultaneously."""
        lane = Lane("bounded", 2)
        active = []
        peak = []

        async def work():
            active.append(1)
            peak.append(len(active))
            await asyncio.sleep(0.05)
            active.pop()

        await asyncio.gather(*[lane.submit(work) for _ in range(4)])
        assert max(peak) <= 2

    @pytest.mark.asyncio
    async def test_stats(self):
        lane = Lane("stats-test", 3)
        stats = lane.stats()
        assert stats.name == "stats-test"
        assert stats.concurrency == 3
        assert stats.active == 0
        assert stats.pending == 0


class TestLaneManager:
    def test_default_lanes(self):
        configs = default_lanes()
        names = {c.name for c in configs}
        assert {"main", "subagent", "team", "cron"} == names

    def test_get_existing(self):
        lm = LaneManager(default_lanes())
        lane = lm.get(LANE_MAIN)
        assert lane is not None
        assert lane.name == LANE_MAIN

    def test_get_fallback_to_main(self):
        lm = LaneManager(default_lanes())
        lane = lm.get("nonexistent-lane")
        # Falls back to main
        assert lane is not None
        assert lane.name == LANE_MAIN

    def test_get_or_create(self):
        lm = LaneManager(default_lanes())
        lane = lm.get_or_create("custom", 5)
        assert lane.name == "custom"
        assert lane.concurrency == 5
        # second call returns same
        assert lm.get_or_create("custom", 5) is lane

    def test_all_stats(self):
        lm = LaneManager(default_lanes())
        stats = lm.all_stats()
        assert len(stats) == 4


# ── Scheduler: per-session serial guarantee ────────────────────────────────────

from pyclaw.scheduler.scheduler import Scheduler


class TestScheduler:
    @pytest.mark.asyncio
    async def test_serial_per_session(self):
        """Two requests to same session must run sequentially."""
        order = []

        async def run_fn(session_key: str, req):
            order.append(f"start-{req}")
            await asyncio.sleep(0.05)
            order.append(f"end-{req}")
            return req

        sched = Scheduler(run_fn=run_fn)
        f1 = await sched.schedule("main", "sess-A", "req1")
        f2 = await sched.schedule("main", "sess-A", "req2")
        await asyncio.gather(f1, f2)

        # Serial: end-req1 must appear before start-req2
        idx_end1 = order.index("end-req1")
        idx_start2 = order.index("start-req2")
        assert idx_end1 < idx_start2, f"Not serial: {order}"

    @pytest.mark.asyncio
    async def test_different_sessions_concurrent(self):
        """Different sessions may run concurrently."""
        started = []

        async def run_fn(session_key: str, req):
            started.append(session_key)
            await asyncio.sleep(0.1)
            return session_key

        sched = Scheduler(run_fn=run_fn)
        f1 = await sched.schedule("main", "sess-X", "r1")
        f2 = await sched.schedule("main", "sess-Y", "r2")

        done, _ = await asyncio.wait(
            [asyncio.ensure_future(f1), asyncio.ensure_future(f2)],
            timeout=0.3,
        )
        # Both should complete within timeout (concurrent)
        assert len(done) == 2

    @pytest.mark.asyncio
    async def test_draining_rejects(self):
        async def run_fn(session_key, req):
            return req

        sched = Scheduler(run_fn=run_fn)
        sched.mark_draining()
        fut = await sched.schedule("main", "sess-drain", "req")
        outcome = await fut
        assert not outcome.ok
        # Error message is either "draining" or "shutting down"
        error_msg = str(outcome.error).lower()
        assert "draining" in error_msg or "shutting down" in error_msg

    @pytest.mark.asyncio
    async def test_outcome_error_on_exception(self):
        async def run_fn(session_key, req):
            raise ValueError("oops")

        sched = Scheduler(run_fn=run_fn)
        fut = await sched.schedule("main", "err-sess", "req")
        outcome = await asyncio.wait_for(fut, timeout=2.0)
        assert not outcome.ok
        assert "oops" in str(outcome.error)

    def test_has_active_sessions_for_agent(self):
        async def run_fn(session_key, req):
            return req

        sched = Scheduler(run_fn=run_fn)
        assert not sched.has_active_sessions_for_agent("agent-123")


# ── Cron: next_run computation ─────────────────────────────────────────────────

class TestCronNextRun:
    def test_compute_next_run_valid(self):
        try:
            from croniter import croniter  # noqa: F401
        except ImportError:
            pytest.skip("croniter not installed")

        from pyclaw.cron.service import _compute_next_run
        from datetime import datetime, timezone

        nxt = _compute_next_run("*/5 * * * *")  # every 5 minutes
        assert nxt is not None
        assert nxt > datetime.now(timezone.utc)

    def test_compute_next_run_invalid_schedule(self):
        try:
            from croniter import croniter  # noqa: F401
        except ImportError:
            pytest.skip("croniter not installed")

        from pyclaw.cron.service import _compute_next_run
        # Invalid schedule should return None gracefully
        result = _compute_next_run("not-a-cron")
        assert result is None

    def test_compute_next_run_no_croniter(self, monkeypatch):
        """Without croniter installed, returns None gracefully."""
        import sys
        monkeypatch.setitem(sys.modules, "croniter", None)
        from pyclaw.cron import service as cron_mod
        # Reload to pick up the None mock
        import importlib
        importlib.reload(cron_mod)
        result = cron_mod._compute_next_run("*/5 * * * *")
        assert result is None


# ── Channel Manager ────────────────────────────────────────────────────────────

from pyclaw.channels.protocol import Channel, InboundMessage, OutboundMessage
from pyclaw.channels.manager import ChannelManager


class MockChannel(Channel):
    def __init__(self, name: str) -> None:
        self._name = name
        self._running = False
        self.sent: list[OutboundMessage] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def channel_type(self) -> str:
        return "mock"

    async def start(self) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    def is_running(self) -> bool:
        return self._running

    async def send(self, msg: OutboundMessage) -> None:
        self.sent.append(msg)


class TestChannelManager:
    @pytest.mark.asyncio
    async def test_register_and_start(self):
        mgr = ChannelManager()
        ch = MockChannel("test-ch")
        mgr.register(ch)
        await mgr.start_all()
        assert ch.is_running()
        await mgr.stop_all()
        assert not ch.is_running()

    @pytest.mark.asyncio
    async def test_send_routes_to_channel(self):
        mgr = ChannelManager()
        ch = MockChannel("my-channel")
        mgr.register(ch)
        await mgr.start_all()

        msg = OutboundMessage(channel="my-channel", chat_id="123", text="hello")
        await mgr.send(msg)
        assert len(ch.sent) == 1
        assert ch.sent[0].text == "hello"
        await mgr.stop_all()

    @pytest.mark.asyncio
    async def test_send_unknown_channel_no_raise(self):
        mgr = ChannelManager()
        msg = OutboundMessage(channel="nonexistent", chat_id="123", text="hi")
        # Should log warning but not raise
        await mgr.send(msg)

    @pytest.mark.asyncio
    async def test_inbound_handler_propagated(self):
        received = []

        async def handler(msg: InboundMessage):
            received.append(msg)

        mgr = ChannelManager()
        ch = MockChannel("ch-inbound")
        mgr.register(ch)
        mgr.set_inbound_handler(handler)

        # Simulate inbound message via internal method
        inbound = InboundMessage(channel="ch-inbound", chat_id="1", user_id="u1",
                                  username="user", text="hello")
        await ch._handle_inbound(inbound)
        assert len(received) == 1
        assert received[0].text == "hello"

    def test_status(self):
        mgr = ChannelManager()
        ch = MockChannel("status-ch")
        mgr.register(ch)
        status = mgr.status()
        assert "status-ch" in status
        assert status["status-ch"]["type"] == "mock"


# ── Format converters ─────────────────────────────────────────────────────────

from pyclaw.channels.format import (
    md_to_telegram, md_to_discord, md_to_slack, md_to_feishu,
    chunk_text, TELEGRAM_MAX, DISCORD_MAX,
)


class TestFormatConverters:
    def test_telegram_bold(self):
        result = md_to_telegram("**hello world**")
        assert "<b>hello world</b>" in result

    def test_telegram_italic(self):
        result = md_to_telegram("*italic*")
        assert "<i>italic</i>" in result

    def test_telegram_code_block(self):
        result = md_to_telegram("```\ncode here\n```")
        assert "<pre>" in result
        assert "code here" in result

    def test_telegram_inline_code(self):
        result = md_to_telegram("`inline`")
        assert "<code>inline</code>" in result

    def test_telegram_escapes_html(self):
        result = md_to_telegram("<script>alert('xss')</script>")
        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_telegram_link(self):
        result = md_to_telegram("[click here](https://example.com)")
        assert 'href="https://example.com"' in result
        assert "click here" in result

    def test_slack_bold(self):
        result = md_to_slack("**bold**")
        assert "*bold*" in result

    def test_slack_link(self):
        result = md_to_slack("[text](https://url.com)")
        assert "<https://url.com|text>" in result

    def test_discord_link_flattened(self):
        result = md_to_discord("[label](https://url.com)")
        assert "label" in result
        assert "https://url.com" in result
        assert "[" not in result

    def test_feishu_strips_markdown(self):
        result = md_to_feishu("**bold** and `code`")
        assert "<b>" not in result
        assert "`" not in result
        assert "bold" in result
        assert "code" in result

    def test_chunk_text_short(self):
        chunks = chunk_text("short", 100)
        assert chunks == ["short"]

    def test_chunk_text_splits_on_paragraph(self):
        text = "A" * 200 + "\n\n" + "B" * 200
        chunks = chunk_text(text, 250)
        assert len(chunks) >= 2
        assert all(len(c) <= 260 for c in chunks)  # slight slack for boundary logic

    def test_chunk_text_hard_split(self):
        text = "x" * 1000
        chunks = chunk_text(text, 100)
        assert len(chunks) == 10
        assert all(len(c) == 100 for c in chunks)

    def test_chunk_empty_string(self):
        assert chunk_text("", 100) == []

    def test_chunk_exact_limit(self):
        text = "a" * 100
        chunks = chunk_text(text, 100)
        assert chunks == [text]

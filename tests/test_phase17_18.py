"""Tests for Phases 17+18: session keys, heartbeat, upgrade, config watcher, i18n."""
from __future__ import annotations

import pytest


# ── Phase 17: Session key builder ─────────────────────────────────────────────

from pyclaw.sessions.key import (
    build_session_key, build_group_topic_session_key,
    build_subagent_session_key, build_cron_session_key,
    build_heartbeat_session_key, build_ws_session_key,
    build_team_session_key,
    parse_session_key,
    is_subagent_session, is_cron_session, is_team_session,
    is_heartbeat_session, is_ws_session,
    PEER_DIRECT, PEER_GROUP,
)


class TestSessionKeys:
    def test_build_direct_session(self):
        key = build_session_key("default", "telegram", PEER_DIRECT, "123456")
        assert key == "agent:default:telegram:direct:123456"

    def test_build_group_session(self):
        key = build_session_key("mybot", "telegram", PEER_GROUP, "-100123")
        assert key == "agent:mybot:telegram:group:-100123"

    def test_build_group_topic(self):
        key = build_group_topic_session_key("default", "telegram", "-100123", 99)
        assert key == "agent:default:telegram:group:-100123:topic:99"

    def test_build_subagent(self):
        key = build_subagent_session_key("default", "my-task")
        assert key == "agent:default:subagent:my-task"

    def test_build_cron(self):
        key = build_cron_session_key("default", "reminder-job-id")
        assert key == "agent:default:cron:reminder-job-id"

    def test_build_heartbeat(self):
        key = build_heartbeat_session_key("default", isolated=False)
        assert key == "agent:default:heartbeat"

    def test_build_heartbeat_isolated(self):
        key = build_heartbeat_session_key("default", isolated=True)
        assert key == "agent:default:heartbeat:isolated"

    def test_build_ws(self):
        key = build_ws_session_key("default", "conv-abc")
        assert key == "agent:default:ws:conv-abc"

    def test_build_team(self):
        key = build_team_session_key("default", "team-1", "chat-2")
        assert key == "agent:default:team:team-1:chat-2"

    def test_parse_session_key(self):
        agent_id, rest = parse_session_key("agent:default:telegram:direct:386246614")
        assert agent_id == "default"
        assert rest == "telegram:direct:386246614"

    def test_parse_invalid_key(self):
        agent_id, rest = parse_session_key("not-a-valid-key")
        assert agent_id == ""
        assert rest == ""

    def test_parse_subagent(self):
        agent_id, rest = parse_session_key("agent:default:subagent:my-task")
        assert agent_id == "default"
        assert rest == "subagent:my-task"

    def test_is_subagent(self):
        assert is_subagent_session("agent:default:subagent:task")
        assert not is_subagent_session("agent:default:telegram:direct:123")

    def test_is_cron(self):
        assert is_cron_session("agent:default:cron:job-1")
        assert not is_cron_session("agent:default:telegram:direct:123")

    def test_is_team(self):
        assert is_team_session("agent:default:team:t1:chat1")
        assert not is_team_session("agent:default:cron:job-1")

    def test_is_heartbeat(self):
        assert is_heartbeat_session("agent:default:heartbeat")
        assert is_heartbeat_session("agent:default:heartbeat:isolated")
        assert not is_heartbeat_session("agent:default:cron:job")

    def test_is_ws(self):
        assert is_ws_session("agent:default:ws:conv-abc")
        assert not is_ws_session("agent:default:heartbeat")


# ── Phase 17: Heartbeat ticker ────────────────────────────────────────────────

from pyclaw.heartbeat.ticker import HeartbeatTicker, TickerConfig, HEARTBEAT_OK_TOKEN


class TestHeartbeatTicker:
    def test_importable(self):
        cfg = TickerConfig()
        ticker = HeartbeatTicker(cfg)
        assert ticker is not None

    def test_heartbeat_ok_token(self):
        assert HEARTBEAT_OK_TOKEN == "HEARTBEAT_OK"

    def test_active_hours_always_active(self):
        from pyclaw.heartbeat.ticker import HeartbeatTicker, TickerConfig
        ticker = HeartbeatTicker(TickerConfig())

        class MockHB:
            active_hours_start = 0
            active_hours_end = 24
            timezone = "UTC"

        assert ticker._is_within_active_hours(MockHB())

    def test_active_hours_restricted(self):
        from pyclaw.heartbeat.ticker import HeartbeatTicker, TickerConfig
        from datetime import datetime, timezone
        ticker = HeartbeatTicker(TickerConfig())

        class MockHB:
            active_hours_start = 9
            active_hours_end = 17
            timezone = "UTC"

        # This test just checks it doesn't crash (actual hour depends on test time)
        result = ticker._is_within_active_hours(MockHB())
        assert isinstance(result, bool)

    def test_midnight_wrap_hours(self):
        from pyclaw.heartbeat.ticker import HeartbeatTicker, TickerConfig
        ticker = HeartbeatTicker(TickerConfig())

        class MockHB:
            active_hours_start = 22
            active_hours_end = 6
            timezone = "UTC"

        # Just verify no exception
        result = ticker._is_within_active_hours(MockHB())
        assert isinstance(result, bool)

    @pytest.mark.asyncio
    async def test_start_stop(self):
        cfg = TickerConfig()  # no stores — ticker will poll but find nothing
        ticker = HeartbeatTicker(cfg)
        ticker.start()
        assert ticker._running
        await ticker.stop()
        assert not ticker._running

    def test_wake_signal(self):
        cfg = TickerConfig()
        ticker = HeartbeatTicker(cfg)
        # wake() before start should not raise (queue gets item but no loop)
        ticker.wake("agent-123")
        assert ticker._wake_queue.qsize() == 1


# ── Phase 17: Schema upgrade validator ────────────────────────────────────────

from pyclaw.upgrade.version import REQUIRED_SCHEMA_VERSION, check_schema


class TestUpgradeVersion:
    def test_required_version(self):
        assert REQUIRED_SCHEMA_VERSION == 28

    @pytest.mark.asyncio
    async def test_check_schema_no_pool(self):
        """With a mock pool that returns a valid row."""
        class MockPool:
            async def fetchrow(self, query):
                return {"version": 28}

        ok, current, required = await check_schema(MockPool())
        assert ok
        assert current == 28
        assert required == 28

    @pytest.mark.asyncio
    async def test_check_schema_outdated(self):
        class MockPool:
            async def fetchrow(self, query):
                return {"version": 15}

        ok, current, required = await check_schema(MockPool())
        assert not ok
        assert current == 15

    @pytest.mark.asyncio
    async def test_check_schema_exception(self):
        class MockPool:
            async def fetchrow(self, query):
                raise Exception("DB error")

        ok, current, required = await check_schema(MockPool())
        assert ok  # unknown — don't block
        assert current == -1


# ── Phase 17: Config watcher ──────────────────────────────────────────────────

class TestConfigWatcher:
    def test_importable(self):
        from pyclaw.hotreload import ConfigWatcher
        watcher = ConfigWatcher("/tmp/nonexistent.json")
        assert watcher is not None

    def test_on_change_registers(self):
        from pyclaw.hotreload import ConfigWatcher
        watcher = ConfigWatcher("/tmp/nonexistent.json")
        called = []
        watcher.on_change(lambda cfg: called.append(cfg))
        assert len(watcher._handlers) == 1


# ── Phase 18: i18n completeness ───────────────────────────────────────────────

from pyclaw.i18n.catalog import T, get_catalog


class TestI18nCompleteness:
    def test_tool_descriptions_in_english(self):
        from pyclaw.i18n.catalog import MSG_TOOL_READ_IMAGE, MSG_TOOL_CREATE_IMAGE
        assert T("en", MSG_TOOL_READ_IMAGE) == "Describe or analyze an image"
        assert T("en", MSG_TOOL_CREATE_IMAGE) == "Generate an image from a text description"

    def test_tool_descriptions_same_in_all_locales(self):
        """Tool descriptions should be English in all locales (LLM-facing)."""
        from pyclaw.i18n.catalog import MSG_TOOL_EXEC
        en = T("en", MSG_TOOL_EXEC)
        vi = T("vi", MSG_TOOL_EXEC)
        zh = T("zh", MSG_TOOL_EXEC)
        assert en == vi == zh  # all English

    def test_status_messages_translated(self):
        from pyclaw.i18n.catalog import MSG_STATUS_WORKING
        en = T("en", MSG_STATUS_WORKING)
        vi = T("vi", MSG_STATUS_WORKING)
        zh = T("zh", MSG_STATUS_WORKING)
        assert en != vi  # different translations
        assert en != zh

    def test_skill_nudge_keys(self):
        from pyclaw.i18n.catalog import MSG_SKILL_NUDGE_POSTSCRIPT
        result = T("en", MSG_SKILL_NUDGE_POSTSCRIPT)
        assert "skill" in result.lower() or "tip" in result.lower()

    def test_new_error_keys(self):
        from pyclaw.i18n.catalog import (
            MSG_STREAMING_NOT_SUPPORTED, MSG_LINKS_NOT_CONFIGURED,
            MSG_TEAMS_NOT_CONFIGURED, MSG_CANNOT_DELETE_DEFAULT_INST,
            MSG_STATUS_PHASE_THINKING, MSG_PROVIDER_MODEL_REQUIRED,
        )
        for key in [MSG_STREAMING_NOT_SUPPORTED, MSG_LINKS_NOT_CONFIGURED,
                    MSG_TEAMS_NOT_CONFIGURED, MSG_CANNOT_DELETE_DEFAULT_INST,
                    MSG_STATUS_PHASE_THINKING, MSG_PROVIDER_MODEL_REQUIRED]:
            result = T("en", key)
            assert result != key, f"Key {key} not translated"

    def test_catalog_key_count(self):
        """English catalog should have 100+ keys now."""
        en_catalog = get_catalog("en")
        assert len(en_catalog) >= 100, f"Only {len(en_catalog)} keys in English catalog"

    def test_vi_catalog_substantial(self):
        vi_catalog = get_catalog("vi")
        assert len(vi_catalog) >= 50

    def test_zh_catalog_substantial(self):
        zh_catalog = get_catalog("zh")
        assert len(zh_catalog) >= 50

    def test_status_detailed_format(self):
        from pyclaw.i18n.catalog import MSG_STATUS_DETAILED
        result = T("en", MSG_STATUS_DETAILED, "doing something", 3, "00:45")
        assert "doing something" in result
        assert "3" in result

"""Final parity tests — verifies all new layers are importable and functional."""
from __future__ import annotations

import pytest


# ── Store/pg layer ────────────────────────────────────────────────────────────

class TestStorePgParity:
    def test_sessions_ops_importable(self):
        from pyclaw.store.pg.sessions_ops import SessionOpsMixin
        assert SessionOpsMixin

    def test_sessions_tokens_importable(self):
        from pyclaw.store.pg.sessions_tokens import SessionTokensMixin
        assert SessionTokensMixin

    def test_sessions_list_importable(self):
        from pyclaw.store.pg.sessions_list import SessionListMixin, SessionListOpts
        opts = SessionListOpts()
        assert opts.limit == 50
        assert opts.order_by == "updated_at"

    def test_skills_crud_importable(self):
        from pyclaw.store.pg.skills_crud import SkillCRUDMixin
        assert SkillCRUDMixin

    def test_skills_grants_importable(self):
        from pyclaw.store.pg.skills_grants import SkillGrantsMixin
        assert SkillGrantsMixin

    def test_skills_content_importable(self):
        from pyclaw.store.pg.skills_content import SkillsContentMixin
        assert SkillsContentMixin

    def test_memory_docs_importable(self):
        from pyclaw.store.pg.memory_docs import PGMemoryDocStore
        assert PGMemoryDocStore

    def test_memory_search_importable(self):
        from pyclaw.store.pg.memory_search import MemorySearchMixin
        assert MemorySearchMixin

    def test_cron_crud_importable(self):
        from pyclaw.store.pg.cron_crud import CronCRUDMixin
        assert CronCRUDMixin

    def test_cron_exec_importable(self):
        from pyclaw.store.pg.cron_exec import CronExecMixin
        assert CronExecMixin

    def test_cron_scan_importable(self):
        from pyclaw.store.pg.cron_scan import CronScanMixin
        m = CronScanMixin()
        assert hasattr(m, 'scan_due_jobs')

    def test_teams_tasks_importable(self):
        from pyclaw.store.pg.teams_tasks import PGTeamTaskStore
        assert PGTeamTaskStore

    def test_teams_lifecycle_importable(self):
        from pyclaw.store.pg.teams_tasks_lifecycle import TaskLifecycleMixin, VALID_TRANSITIONS
        m = TaskLifecycleMixin()
        assert m.is_valid_transition("pending", "in_progress")
        assert not m.is_valid_transition("done", "in_progress")

    def test_agents_context_importable(self):
        from pyclaw.store.pg.agents_context import AgentsContextMixin
        assert AgentsContextMixin

    def test_knowledge_graph_reexport(self):
        from pyclaw.store.pg.knowledge_graph import PGKnowledgeGraphStore
        assert PGKnowledgeGraphStore

    def test_factory_reexport(self):
        from pyclaw.store.pg.factory import new_pg_stores, Stores
        assert new_pg_stores
        assert Stores

    def test_pool_importable(self):
        from pyclaw.store.pg.pool import create_pool
        assert create_pool


# ── Agent layer ───────────────────────────────────────────────────────────────

class TestAgentParity:
    def test_router_importable(self):
        from pyclaw.agent.router import AgentRouter
        router = AgentRouter()
        assert router.list_agents() == []

    def test_toolloop_detector(self):
        from pyclaw.agent.toolloop import ToolLoopDetector, MUTATING_TOOLS
        d = ToolLoopDetector()
        h = d.record("write_file", {"path": "test.py", "content": "x"})
        assert h
        level, msg = d.detect("write_file", h)
        assert level == ""  # no loop yet

    def test_pruning_remove_orphans(self):
        from pyclaw.agent.pruning import remove_orphaned_tool_results
        messages = [
            {"role": "assistant", "content": [{"type": "tool_result", "tool_use_id": "missing-id", "content": "x"}]},
        ]
        cleaned = remove_orphaned_tool_results(messages)
        assert len(cleaned) == 0 or (cleaned[0]["content"] == [] or cleaned[0]["content"] == "")

    def test_loop_history_estimate_tokens(self):
        from pyclaw.agent.loop_history import estimate_token_count
        msgs = [{"role": "user", "content": "hello world"}]
        count = estimate_token_count(msgs)
        assert count > 0

    def test_loop_compact_should_compact(self):
        from pyclaw.agent.loop_compact import should_compact
        msgs = [{"role": "user", "content": "x" * 10000}] * 10
        assert should_compact(msgs, context_window=10000)

    def test_resolver_importable(self):
        from pyclaw.agent.resolver import AgentResolver, AgentConfig
        assert AgentResolver

    def test_loop_types_importable(self):
        from pyclaw.agent.loop_types import AgentEvent, AgentEventType, RunResult, RunKind
        event = AgentEvent(type=AgentEventType.RUN_STARTED)
        assert event.type == "run.started"
        result = RunResult(text="hello", ok=True)
        assert result.text == "hello"

    def test_inject_queue(self):
        from pyclaw.agent.inject import InjectionQueue
        q = InjectionQueue()
        q.inject("sess-1", "steer message")
        assert q.has_injection("sess-1")
        msg = q.consume("sess-1")
        assert msg == "steer message"
        assert not q.has_injection("sess-1")

    def test_systemprompt_sections(self):
        from pyclaw.agent.systemprompt_sections import (
            build_datetime_section, build_workspace_section
        )
        dt = build_datetime_section()
        assert "UTC" in dt or "2026" in dt
        ws = build_workspace_section("/home/user/workspace")
        assert "workspace" in ws.lower()

    def test_memoryflush_resolve(self):
        from pyclaw.agent.memoryflush import resolve_memory_flush_settings
        settings = resolve_memory_flush_settings(None)
        assert settings is not None
        assert settings.enabled

    def test_loop_tracing(self):
        from pyclaw.agent.loop_tracing import LLMSpan, LoopTracer
        tracer = LoopTracer("run-1", "agent-1", "sess-1")
        span = tracer.start_llm_span("test call", "claude-3", "anthropic")
        tracer.finish_span(span, input_tokens=100, output_tokens=50)
        total_in, total_out = tracer.total_tokens()
        assert total_in == 100
        assert total_out == 50

    def test_extractive_memory(self):
        from pyclaw.agent.extractive_memory import extractive_memory_fallback
        msgs = [
            {"role": "user", "content": "I prefer dark mode always. Let's go with React for the frontend."},
            {"role": "assistant", "content": "Decided to use TypeScript. The API is at https://api.example.com"},
        ]
        result = extractive_memory_fallback(msgs)
        assert "React" in result or "TypeScript" in result or "api.example.com" in result


# ── Channels layer ────────────────────────────────────────────────────────────

class TestChannelsParity:
    def test_quota_checker_importable(self):
        from pyclaw.channels.quota import QuotaChecker, QuotaConfig
        cfg = QuotaConfig(per_hour=100)
        assert cfg.per_hour == 100

    def test_ratelimit_importable(self):
        from pyclaw.channels.ratelimit import WebhookRateLimiter
        limiter = WebhookRateLimiter()
        assert limiter.allow("test-key")

    def test_ratelimit_blocks_after_limit(self):
        from pyclaw.channels.ratelimit import WebhookRateLimiter
        limiter = WebhookRateLimiter(window=60.0, max_hits=3)
        for _ in range(3):
            assert limiter.allow("key1")
        assert not limiter.allow("key1")

    def test_history_importable(self):
        from pyclaw.channels.history import PendingHistory, HistoryMessage
        ph = PendingHistory("test-channel")
        msg = HistoryMessage(sender="Alice", sender_id="u1", body="hello")
        count = ph.record("key-1", msg)
        assert count == 1
        msgs = ph.get("key-1")
        assert msgs[0].body == "hello"

    def test_history_format(self):
        from pyclaw.channels.history import PendingHistory, HistoryMessage
        ph = PendingHistory("test")
        ph.record("k", HistoryMessage("Alice", "u1", "hi"))
        ph.record("k", HistoryMessage("Bob", "u2", "hello"))
        fmt = ph.format_for_context("k")
        assert "Alice" in fmt
        assert "Bob" in fmt

    def test_think_tag_parser(self):
        from pyclaw.channels.think_tag_parser import strip_think_tags
        text = "Normal text <think>internal thinking</think> more text"
        clean, thinking = strip_think_tags(text)
        assert "Normal text" in clean
        assert "more text" in clean
        assert "internal thinking" not in clean
        assert "internal thinking" in thinking

    def test_channel_types(self):
        from pyclaw.channels.channel_types import (
            DMPolicy, GroupPolicy, MsgContext, is_internal_channel
        )
        assert is_internal_channel("ws")
        assert not is_internal_channel("telegram")
        ctx = MsgContext(channel="telegram", chat_id="123")
        assert ctx.channel == "telegram"

    def test_runs_registry(self):
        from pyclaw.channels.runs import RunContext, RunRegistry
        reg = RunRegistry()
        ctx = RunContext(channel_name="telegram", chat_id="123")
        reg.register("run-1", ctx)
        got = reg.get("run-1")
        assert got.channel_name == "telegram"
        assert reg.count() == 1
        reg.unregister("run-1")
        assert reg.count() == 0


# ── Tools layer ───────────────────────────────────────────────────────────────

class TestToolsParity:
    def test_tool_result_creation(self):
        from pyclaw.tools.types import ToolResult, new_result, error_result
        r = new_result("hello")
        assert r.for_llm == "hello"
        assert not r.is_error
        e = error_result("oops")
        assert e.is_error

    def test_heartbeat_tool(self):
        from pyclaw.tools.heartbeat import HeartbeatTool
        t = HeartbeatTool()
        assert t.name == "heartbeat"

    @pytest.mark.asyncio
    async def test_heartbeat_execute(self):
        from pyclaw.tools.heartbeat import HeartbeatTool
        t = HeartbeatTool()
        result = await t.execute({})
        assert result == "ok"

    def test_read_image_importable(self):
        from pyclaw.tools.read_image import ReadImageTool
        t = ReadImageTool()
        assert t.name == "read_image"

    def test_create_audio_importable(self):
        from pyclaw.tools.create_audio import CreateAudioTool
        t = CreateAudioTool()
        assert t.name == "create_audio"

    def test_read_document_importable(self):
        from pyclaw.tools.read_document import ReadDocumentTool
        t = ReadDocumentTool()
        assert t.name == "read_document"

    def test_read_video_importable(self):
        from pyclaw.tools.read_video import ReadVideoTool
        t = ReadVideoTool()
        assert t.name == "read_video"

    def test_credential_context(self):
        from pyclaw.tools.credential_context import CredentialContext
        ctx = CredentialContext()
        ctx.set("OPENAI_API_KEY", "sk-test")
        assert ctx.get("OPENAI_API_KEY") == "sk-test"
        env = ctx.as_env()
        assert env["OPENAI_API_KEY"] == "sk-test"

    def test_media_provider_chain(self):
        from pyclaw.tools.media_provider_chain import MediaProviderChain
        chain = MediaProviderChain()
        assert chain is not None

    def test_sandbox_utils(self):
        from pyclaw.tools.sandbox_utils import is_in_docker, get_sandbox_workspace
        # In test env, not in docker
        result = is_in_docker()
        assert isinstance(result, bool)
        ws = get_sandbox_workspace("/tmp/ws")
        assert ws == "/tmp/ws"

    def test_workspace_interceptor(self):
        from pyclaw.tools.workspace_interceptor import WorkspaceInterceptor
        wi = WorkspaceInterceptor("/team/workspace")
        assert wi.resolve_workspace("/default") == "/team/workspace"

    def test_tool_shell_deny_groups(self):
        from pyclaw.tools.shell_deny_groups import CORE_DENY, MEDIUM_DENY
        assert isinstance(CORE_DENY, list)

    def test_all_reexports_importable(self):
        import pyclaw.tools.cron
        import pyclaw.tools.datetime
        import pyclaw.tools.edit
        import pyclaw.tools.filesystem
        import pyclaw.tools.tts
        import pyclaw.tools.sessions
        import pyclaw.tools.message
        import pyclaw.tools.web_fetch
        import pyclaw.tools.scrub
        assert True


# ── Sessions manager ──────────────────────────────────────────────────────────

class TestSessionsManager:
    def test_session_key_round_trip(self):
        from pyclaw.sessions.manager import make_session_key, parse_session_key
        key = make_session_key("agent-1", "telegram", "user-42")
        assert key == "agent:agent-1:telegram:user-42"
        parsed = parse_session_key(key)
        assert parsed["agent_id"] == "agent-1"
        assert parsed["channel"] == "telegram"
        assert parsed["user_id"] == "user-42"

    def test_extract_helpers(self):
        from pyclaw.sessions.manager import (
            extract_agent_id_from_key, extract_channel_from_key, extract_user_id_from_key
        )
        key = "agent:my-agent:slack:user-100"
        assert extract_agent_id_from_key(key) == "my-agent"
        assert extract_channel_from_key(key) == "slack"
        assert extract_user_id_from_key(key) == "user-100"

    @pytest.mark.asyncio
    async def test_mutex_manager(self):
        import asyncio
        from pyclaw.sessions.manager import SessionMutexManager
        mgr = SessionMutexManager()
        lock = mgr.get_lock("sess-1")
        assert lock is not None
        assert mgr.count() >= 1

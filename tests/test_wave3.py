"""Wave 3 tests: protocol frames, event bus, WS router, providers, rate limiter."""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest

# ── Protocol frame tests ───────────────────────────────────────────────────────

from pyclaw.ws.protocol import (
    PROTOCOL_VERSION, FRAME_REQ, FRAME_RES, FRAME_EVENT,
    RequestFrame, ResponseFrame, EventFrame, ErrorShape,
    ok_response, error_response, make_event, parse_frame,
)


class TestProtocolFrames:
    def test_request_from_dict(self):
        data = {"type": "req", "id": "abc", "method": "chat.send", "params": {"message": "hi"}}
        frame = RequestFrame.from_dict(data)
        assert frame.id == "abc"
        assert frame.method == "chat.send"
        assert frame.params == {"message": "hi"}

    def test_ok_response_json(self):
        resp = ok_response("req-1", {"key": "value"})
        parsed = json.loads(resp.to_json())
        assert parsed["type"] == FRAME_RES
        assert parsed["id"] == "req-1"
        assert parsed["ok"] is True
        assert parsed["payload"] == {"key": "value"}

    def test_error_response_json(self):
        resp = error_response("req-1", "not_found", "agent not found")
        parsed = json.loads(resp.to_json())
        assert parsed["ok"] is False
        assert parsed["error"]["code"] == "not_found"
        assert parsed["error"]["message"] == "agent not found"

    def test_event_json(self):
        evt = make_event("chat", {"type": "chunk", "content": "hello"}, seq=42)
        parsed = json.loads(evt.to_json())
        assert parsed["type"] == FRAME_EVENT
        assert parsed["event"] == "chat"
        assert parsed["seq"] == 42
        assert parsed["payload"]["content"] == "hello"

    def test_parse_frame_valid(self):
        raw = json.dumps({"type": "req", "id": "x", "method": "connect", "params": {}})
        frame = parse_frame(raw)
        assert frame is not None
        assert frame.method == "connect"

    def test_parse_frame_invalid(self):
        assert parse_frame("not json") is None
        assert parse_frame(json.dumps({"type": "event"})) is None  # not req type

    def test_error_shape_serialization(self):
        err = ErrorShape(code="rate_limited", message="too fast", retryable=True, retry_after_ms=1000)
        d = err.to_dict()
        assert d["retryable"] is True
        assert d["retryAfterMs"] == 1000


# ── Event bus tests ────────────────────────────────────────────────────────────

from pyclaw.ws.bus import EventBus, Event


class TestEventBus:
    @pytest.mark.asyncio
    async def test_subscribe_and_receive(self):
        bus = EventBus()
        q = await bus.subscribe("sub1")
        bus.publish(Event(name="test", payload={"x": 1}))
        event = await asyncio.wait_for(q.get(), timeout=1.0)
        assert event.name == "test"
        assert event.payload == {"x": 1}

    @pytest.mark.asyncio
    async def test_filter_by_user(self):
        bus = EventBus()
        q = await bus.subscribe("sub1", filter_fn=lambda e: e.user_id == "user-1")
        bus.publish(Event(name="test", payload={}, user_id="user-2"))
        bus.publish(Event(name="test", payload={"match": True}, user_id="user-1"))
        event = await asyncio.wait_for(q.get(), timeout=1.0)
        assert event.payload["match"] is True

    @pytest.mark.asyncio
    async def test_unsubscribe(self):
        bus = EventBus()
        q = await bus.subscribe("sub1")
        await bus.unsubscribe("sub1")
        bus.publish(Event(name="test", payload={}))
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(q.get(), timeout=0.05)

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self):
        bus = EventBus()
        q1 = await bus.subscribe("s1")
        q2 = await bus.subscribe("s2")
        bus.publish(Event(name="broadcast", payload={}))
        e1 = await asyncio.wait_for(q1.get(), timeout=1.0)
        e2 = await asyncio.wait_for(q2.get(), timeout=1.0)
        assert e1.name == e2.name == "broadcast"

    @pytest.mark.asyncio
    async def test_full_queue_drops_event(self):
        """Full queue should not block publisher."""
        bus = EventBus(queue_size=1)
        await bus.subscribe("sub1")  # subscribe but don't drain
        for _ in range(10):
            bus.publish(Event(name="test", payload={}))  # should not raise


# ── WS Client tests ────────────────────────────────────────────────────────────

from pyclaw.ws.client import WSClient
from unittest.mock import AsyncMock, MagicMock


class TestWSClient:
    def _make_client(self):
        ws = AsyncMock()
        ws.send_text = AsyncMock()
        return WSClient(id="c-1", websocket=ws)

    def test_sequence_counter(self):
        client = self._make_client()
        assert client.next_seq() == 1
        assert client.next_seq() == 2
        assert client.next_seq() == 3

    def test_enqueue_event(self):
        client = self._make_client()
        evt = make_event("test", {})
        client.enqueue_event(evt)
        assert client._event_queue.qsize() == 1

    def test_is_session_busy_false(self):
        client = self._make_client()
        assert not client.is_session_busy("sess-1")

    def test_cancel_nonexistent_run(self):
        client = self._make_client()
        assert not client.cancel_run("nonexistent-session")

    @pytest.mark.asyncio
    async def test_send_response(self):
        client = self._make_client()
        resp = ok_response("r-1", {"ok": True})
        await client.send_response(resp)
        client.websocket.send_text.assert_called_once()


# ── Method Router tests ────────────────────────────────────────────────────────

from pyclaw.ws.router import MethodRouter, make_connect_handler


class TestMethodRouter:
    def _make_client(self):
        ws = AsyncMock()
        ws.send_text = AsyncMock()
        return WSClient(id="c-1", websocket=ws)

    @pytest.mark.asyncio
    async def test_dispatch_unknown_method(self):
        router = MethodRouter()
        client = self._make_client()
        frame = RequestFrame(type=FRAME_REQ, id="r-1", method="nonexistent")
        client.authenticated = True
        await router.dispatch(client, frame)
        client.websocket.send_text.assert_called_once()
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["ok"] is False
        assert resp["error"]["code"] == "not_found"

    @pytest.mark.asyncio
    async def test_dispatch_requires_auth(self):
        router = MethodRouter()

        async def _handler(c, f):
            await c.send_response(ok_response(f.id, {}))

        router.register("agents.list", _handler)
        client = self._make_client()
        client.authenticated = False  # not authenticated
        frame = RequestFrame(type=FRAME_REQ, id="r-1", method="agents.list")
        await router.dispatch(client, frame)
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["error"]["code"] == "unauthorized"

    @pytest.mark.asyncio
    async def test_connect_no_token_required(self):
        """When gateway_token is empty, any connect succeeds."""
        router = MethodRouter()
        router.register("connect", make_connect_handler(""))  # no token required
        client = self._make_client()
        frame = RequestFrame(
            type=FRAME_REQ, id="r-1", method="connect",
            params={"version": PROTOCOL_VERSION, "userId": "user-1", "locale": "en"},
        )
        await router.dispatch(client, frame)
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["ok"] is True
        assert client.authenticated is True
        assert client.user_id == "user-1"
        assert client.locale == "en"

    @pytest.mark.asyncio
    async def test_connect_wrong_token(self):
        router = MethodRouter()
        router.register("connect", make_connect_handler("secret-token"))
        client = self._make_client()
        frame = RequestFrame(
            type=FRAME_REQ, id="r-1", method="connect",
            params={"token": "wrong", "userId": "user-1"},
        )
        await router.dispatch(client, frame)
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["ok"] is False
        assert not client.authenticated

    @pytest.mark.asyncio
    async def test_connect_correct_token(self):
        router = MethodRouter()
        router.register("connect", make_connect_handler("secret-token"))
        client = self._make_client()
        frame = RequestFrame(
            type=FRAME_REQ, id="r-1", method="connect",
            params={"token": "secret-token", "userId": "user-1"},
        )
        await router.dispatch(client, frame)
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["ok"] is True
        assert client.authenticated

    @pytest.mark.asyncio
    async def test_version_mismatch(self):
        router = MethodRouter()
        router.register("connect", make_connect_handler(""))
        client = self._make_client()
        frame = RequestFrame(
            type=FRAME_REQ, id="r-1", method="connect",
            params={"version": 99, "userId": "user-1"},
        )
        await router.dispatch(client, frame)
        resp = json.loads(client.websocket.send_text.call_args[0][0])
        assert resp["ok"] is False


# ── Rate limiter tests ─────────────────────────────────────────────────────────

from pyclaw.ws.ratelimit import RateLimiter


class TestRateLimiter:
    def test_allows_within_burst(self):
        rl = RateLimiter(rate=1.0, burst=5)
        for _ in range(5):
            assert rl.allow("client-1")

    def test_blocks_after_burst(self):
        rl = RateLimiter(rate=0.001, burst=2)
        assert rl.allow("c")
        assert rl.allow("c")
        assert not rl.allow("c")  # exceeded burst

    def test_different_clients_independent(self):
        rl = RateLimiter(rate=0.001, burst=1)
        assert rl.allow("c1")
        assert rl.allow("c2")  # separate bucket

    def test_disabled_rate_limiter(self):
        rl = RateLimiter(rate=0)  # disabled
        for _ in range(100):
            assert rl.allow("c")

    def test_remove_cleans_up(self):
        rl = RateLimiter(rate=1.0, burst=1)
        rl.allow("c")
        rl.remove("c")
        assert "c" not in rl._buckets


# ── Provider tests ─────────────────────────────────────────────────────────────

from pyclaw.providers.dashscope import DashScopeProvider, _THINKING_MODELS
from pyclaw.providers.gemini import GeminiProvider
from pyclaw.providers.ollama import OllamaProvider
from pyclaw.providers.costs import estimate_tokens, calculate_cost, get_pricing, ModelPricing
from pyclaw.providers.types import Usage


class TestDashScopeProvider:
    def test_name(self):
        p = DashScopeProvider(api_key="key")
        assert p.name() == "dashscope"

    def test_thinking_model_detection(self):
        p = DashScopeProvider(api_key="key")
        assert p.supports_thinking("qwen3-max")
        assert p.supports_thinking("qwen3-32b")
        assert not p.supports_thinking("qwen3-plus")  # not in thinking list

    @pytest.mark.asyncio
    async def test_stream_falls_back_with_tools(self):
        """With tools present, chat_stream should fall back to chat."""
        from pyclaw.providers.types import ChatRequest, Message, ToolDefinition, ToolFunctionSchema
        from unittest.mock import patch, AsyncMock
        from pyclaw.providers.types import ChatResponse

        p = DashScopeProvider(api_key="key")

        mock_response = ChatResponse(content="response without stream", finish_reason="stop")
        with patch.object(p, 'chat', new_callable=AsyncMock, return_value=mock_response):
            req = ChatRequest(
                messages=[Message(role="user", content="hi")],
                tools=[ToolDefinition(function=ToolFunctionSchema(name="t", description="d", parameters={}))],
            )
            chunks = []
            async for chunk in p.chat_stream(req):
                chunks.append(chunk)
            assert any(c.content == "response without stream" for c in chunks)
            assert chunks[-1].done is True


class TestGeminiProvider:
    def test_name(self):
        p = GeminiProvider(api_key="key")
        assert p.name() == "gemini"

    def test_url_includes_api_key(self):
        p = GeminiProvider(api_key="my-key")
        url = p._url("/chat/completions")
        assert "key=my-key" in url


class TestOllamaProvider:
    def test_name(self):
        p = OllamaProvider()
        assert p.name() == "ollama"

    def test_default_base(self):
        p = OllamaProvider()
        assert "11434" in p._base_url


class TestCostTracking:
    def test_estimate_tokens(self):
        assert estimate_tokens("hello world") > 0
        assert estimate_tokens("a" * 400) == 100

    def test_calculate_cost(self):
        pricing = ModelPricing(input_per_million=3.0, output_per_million=15.0)
        usage = Usage(prompt_tokens=1000, completion_tokens=500, total_tokens=1500)
        cost = calculate_cost(usage, pricing)
        assert cost == round(1000 * 3.0 / 1_000_000 + 500 * 15.0 / 1_000_000, 8)

    def test_get_known_pricing(self):
        pricing = get_pricing("claude-sonnet-4-6")
        assert pricing is not None
        assert pricing.input_per_million == 3.0

    def test_get_unknown_pricing(self):
        assert get_pricing("unknown-model-xyz") is None

    def test_zero_cost_without_pricing(self):
        usage = Usage(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        assert calculate_cost(usage, None) == 0.0

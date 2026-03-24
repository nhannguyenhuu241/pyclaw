"""chat.send + chat.abort WS RPC methods.

Mirrors Go's internal/gateway/methods/chat.go.
chat.send: start agent loop, stream events back to client.
chat.abort: cancel the running task for a session.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_NOT_FOUND, ERR_INVALID_REQUEST, ERR_UNAUTHORIZED,
    RequestFrame,
    error_response, ok_response, make_event,
)


def _parse_chat_send(params: Any) -> tuple[str, str, str, bool]:
    """Returns (message, agent_id, session_key, stream)."""
    if not isinstance(params, dict):
        return "", "", "", False
    message = params.get("message", "")
    agent_id = params.get("agentId", "") or params.get("agent_id", "")
    session_key = params.get("sessionKey", "") or params.get("session_key", "")
    stream = bool(params.get("stream", True))
    return message, agent_id, session_key, stream


def _session_key_for(agent_key: str, user_id: str, provided: str) -> str:
    if provided:
        return provided
    return f"agent:{agent_key}:ws:{user_id}"


def make_chat_methods(pool, encryption_key: str):
    """Build chat.send and chat.abort handlers bound to DB pool."""

    async def handle_chat_send(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(
                error_response(frame.id, ERR_UNAUTHORIZED, "userId required")
            )
            return

        message, agent_id, session_key, stream = _parse_chat_send(frame.params)
        if not message:
            await client.send_response(
                error_response(frame.id, ERR_INVALID_REQUEST, "message is required")
            )
            return
        if not agent_id:
            agent_id = "default"

        # Load agent + provider
        from pyclaw.store.pg.agents import PGAgentStore
        from pyclaw.providers.factory import ProviderFactory

        agent_store = PGAgentStore(pool)
        agent = await agent_store.get_by_key(agent_id)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, f"agent '{agent_id}' not found"))
            return

        # ACL check
        if not await agent_store.has_access(agent.id, client.user_id):
            await client.send_response(error_response(frame.id, "forbidden", "access denied"))
            return

        factory = ProviderFactory(pool, encryption_key)
        provider = await factory.get(agent.provider)
        if not provider:
            await client.send_response(error_response(frame.id, "provider_unavailable", f"provider '{agent.provider}' not configured"))
            return

        # Build run components
        from pyclaw.agent.loop import AgentLoop, LoopConfig
        from pyclaw.agent.history import SessionHistory
        from pyclaw.agent.types import RunRequest
        from pyclaw.tools.builtin import build_default_registry

        sess_key = _session_key_for(agent_id, client.user_id, session_key)
        run_id = str(uuid.uuid4())

        # Prevent concurrent runs on the same session
        if client.is_session_busy(sess_key):
            await client.send_response(ok_response(frame.id, {"injected": False, "busy": True}))
            return

        tool_registry = build_default_registry(
            workspace=agent.workspace or ".",
            restrict_to_workspace=agent.restrict_to_workspace,
        )

        def on_event(event):
            """Forward agent events to this WS client."""
            evt = make_event("agent", {"type": event.type, "agentId": event.agent_id,
                                        "runId": event.run_id, "payload": event.payload},
                              seq=client.next_seq())
            client.enqueue_event(evt)

        loop_cfg = LoopConfig(
            agent_id=agent.agent_key,
            agent_uuid=agent.id,
            agent_type=agent.agent_type or "open",
            provider=provider,
            model=agent.model,
            context_window=agent.context_window or 200000,
            max_iterations=agent.max_tool_iterations or 20,
            workspace=agent.workspace or ".",
            tool_registry=tool_registry,
            session_history=SessionHistory(pool),
            on_event=on_event,
        )
        loop = AgentLoop(loop_cfg)

        run_req = RunRequest(
            session_key=sess_key,
            message=message,
            run_id=run_id,
            user_id=client.user_id,
            stream=stream,
            channel="ws",
        )

        # Run agent in background task
        async def _run():
            try:
                if stream:
                    async for chunk in loop.run_stream(run_req):
                        evt = make_event("chat", {"type": "chunk", "content": chunk, "runId": run_id},
                                          seq=client.next_seq())
                        client.enqueue_event(evt)
                else:
                    result = await loop.run(run_req)
                    evt = make_event("chat", {"type": "message", "content": result.content, "runId": run_id},
                                      seq=client.next_seq())
                    client.enqueue_event(evt)
            except asyncio.CancelledError:
                client.enqueue_event(make_event("agent", {"type": "run.cancelled", "runId": run_id},
                                                  seq=client.next_seq()))
            except Exception as exc:
                client.enqueue_event(make_event("agent", {"type": "run.failed",
                                                            "runId": run_id, "payload": {"error": str(exc)}},
                                                  seq=client.next_seq()))
            finally:
                client.cleanup_run(sess_key)

        # IMPORTANT: register task BEFORE sending ACK to prevent cancellation race
        task = asyncio.create_task(_run())
        client.track_run(sess_key, task)

        # ACK after task is registered (safe to cancel from now on)
        await client.send_response(ok_response(frame.id, {"runId": run_id, "sessionKey": sess_key}))

    async def handle_chat_abort(client: WSClient, frame: RequestFrame) -> None:
        params = frame.params or {}
        session_key = (params.get("sessionKey") or params.get("session_key", "")) if isinstance(params, dict) else ""
        if not session_key:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return

        cancelled = client.cancel_run(session_key)
        await client.send_response(ok_response(frame.id, {"cancelled": cancelled}))

    return handle_chat_send, handle_chat_abort

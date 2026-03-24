"""FastAPI WebSocket endpoint at /ws.

Implements Protocol v3 frame handling:
- Read pump: parse frames → dispatch to method router
- Write pump: drain per-client event queue → send to WS
- Graceful disconnect: cancel active runs, unsubscribe from bus
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from pyclaw.config import get as get_config
from pyclaw.logging_config import get_logger
from pyclaw.ws.bus import get_bus
from pyclaw.ws.client import get_manager
from pyclaw.ws.protocol import ERR_RATE_LIMITED, error_response, parse_frame
from pyclaw.ws.ratelimit import RateLimiter
from pyclaw.ws.router import MethodRouter, make_connect_handler

logger = get_logger("pyclaw.ws")

router = APIRouter(tags=["websocket"])

# Shared rate limiter (10 msg/s, burst 30)
_rate_limiter = RateLimiter(rate=10.0, burst=30)


def build_router() -> MethodRouter:
    """Build and wire the method router with all handlers."""
    from pyclaw import db as db_module
    from pyclaw.ws.methods.chat import make_chat_methods
    from pyclaw.ws.methods.agents import make_agents_methods
    from pyclaw.ws.methods.misc import make_misc_methods

    cfg = get_config()
    try:
        pool = db_module.get()
    except RuntimeError:
        pool = None

    method_router = MethodRouter()

    # connect (no DB needed)
    method_router.register("connect", make_connect_handler(cfg.gateway.token))

    if pool:
        # Chat methods
        chat_send, chat_abort = make_chat_methods(pool, cfg.encryption_key)
        method_router.register("chat.send", chat_send)
        method_router.register("chat.abort", chat_abort)

        # chat.history — Wave 3 stub (full implementation in Wave 3 extension or Wave 4)
        async def _chat_history_stub(client, frame):
            from pyclaw.store.pg.sessions import PGSessionStore
            from pyclaw.agent.history import SessionHistory, _deserialize_messages
            params = frame.params or {}
            session_key = (params.get("sessionKey") or params.get("session_key", "")) if isinstance(params, dict) else ""
            if not session_key:
                await client.send_response(error_response(frame.id, "invalid_request", "sessionKey required"))
                return
            import uuid as _uuid
            # Try to fetch messages from DB
            row = await pool.fetchrow(
                "SELECT messages FROM sessions WHERE session_key = $1", session_key
            )
            messages_raw = row["messages"] if row else []
            messages = _deserialize_messages(messages_raw)
            await client.send_response(ok_response(frame.id, {
                "messages": [{"role": m.role, "content": m.content} for m in messages]
            }))

        method_router.register("chat.history", _chat_history_stub)

        # Agent methods
        for name, handler in make_agents_methods(pool).items():
            method_router.register(name, handler)

        # Misc methods (legacy — sessions/skills/cron stubs)
        for name, handler in make_misc_methods(pool).items():
            method_router.register(name, handler)

        # Phase 8: expanded WS methods
        from pyclaw.ws.methods.sessions import make_sessions_methods
        from pyclaw.ws.methods.skills import make_skills_methods
        from pyclaw.ws.methods.cron import make_cron_methods
        from pyclaw.ws.methods.providers import make_providers_methods
        from pyclaw.ws.methods.api_keys import make_api_keys_methods
        from pyclaw.ws.methods.channel_instances import make_channel_instances_methods
        from pyclaw.ws.methods.agent_links import make_agent_links_methods
        from pyclaw.ws.methods.tenants import make_tenants_methods
        from pyclaw.ws.methods.teams import make_teams_methods
        from pyclaw.ws.methods.usage import make_usage_methods
        from pyclaw.ws.methods.audit import make_audit_methods
        from pyclaw.ws.methods.pairing import make_pairing_methods
        from pyclaw.ws.methods.heartbeat import make_heartbeat_methods
        from pyclaw.ws.methods.send import make_send_methods

        enc_key = cfg.encryption_key

        for name, handler in make_sessions_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_skills_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_cron_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_providers_methods(pool, enc_key).items():
            method_router.register(name, handler)
        for name, handler in make_api_keys_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_channel_instances_methods(pool, enc_key).items():
            method_router.register(name, handler)
        for name, handler in make_agent_links_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_tenants_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_teams_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_usage_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_audit_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_pairing_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_heartbeat_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_send_methods().items():
            method_router.register(name, handler)

        # Phases 26-31: new WS methods
        from pyclaw.ws.methods.config import make_config_methods
        from pyclaw.ws.methods.logs import make_logs_methods
        from pyclaw.ws.methods.access import make_access_methods
        from pyclaw.ws.methods.channels_list import make_channels_list_methods
        for name, handler in make_config_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_logs_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_access_methods(pool).items():
            method_router.register(name, handler)
        for name, handler in make_channels_list_methods().items():
            method_router.register(name, handler)
        from pyclaw.ws.methods.teams_workspace import make_teams_workspace_methods
        for name, handler in make_teams_workspace_methods(pool).items():
            method_router.register(name, handler)
        from pyclaw.ws.methods.exec_approval_ws import make_exec_approval_methods
        for name, handler in make_exec_approval_methods().items():
            method_router.register(name, handler)
        from pyclaw.ws.methods.agents_identity import make_agents_identity_methods
        for name, handler in make_agents_identity_methods(pool).items():
            method_router.register(name, handler)
        # Phases 39-42: new WS methods
        from pyclaw.ws.methods.teams_crud import make_teams_members_methods
        for name, handler in make_teams_members_methods(pool).items():
            method_router.register(name, handler)
        from pyclaw.ws.methods.teams_tasks import make_teams_tasks_methods
        for name, handler in make_teams_tasks_methods(pool).items():
            method_router.register(name, handler)
        from pyclaw.ws.methods.config_permissions import make_config_permissions_methods
        for name, handler in make_config_permissions_methods(pool).items():
            method_router.register(name, handler)
        # 100% coverage: all remaining missing methods
        from pyclaw.ws.methods.missing_methods import make_all_missing_methods
        for name, handler in make_all_missing_methods(pool).items():
            method_router.register(name, handler)

        # Go↔Python naming aliases (Go uses different method names)
        _alias_map = {
            # agents.links.* ↔ agent_links.*
            "agents.links.list":    "agent_links.list",
            "agents.links.create":  "agent_links.create",
            "agents.links.update":  "agent_links.update",
            "agents.links.delete":  "agent_links.delete",
            # channels.instances.* ↔ channel_instances.*
            "channels.instances.list":   "channel_instances.list",
            "channels.instances.get":    "channel_instances.get",
            "channels.instances.create": "channel_instances.create",
            "channels.instances.update": "channel_instances.update",
            "channels.instances.delete": "channel_instances.delete",
            # device.pair.* ↔ pairing.*
            "device.pair.request": "pairing.request",
            "device.pair.approve": "pairing.approve",
            "device.pair.deny":    "pairing.deny",
            "device.pair.list":    "pairing.list_pending",
            "device.pair.revoke":  "pairing.revoke",
            # exec.approval.* ↔ exec.*
            "exec.approval.approve": "exec.approve",
            "exec.approval.deny":    "exec.deny",
            "exec.approval.list":    "exec.pending",
            # heartbeat / logs / quota renames
            "heartbeat.set":  "heartbeat.upsert",
            "logs.tail":      "logs.start",
            "quota.usage":    "quota.get",
            # teams.tasks.* ↔ teams.task.* (singular vs plural)
            "teams.tasks.list":   "teams.task.list",
            "teams.tasks.get":    "teams.task.get",
            "teams.tasks.create": "teams.task.create",
            # teams.workspace.read ↔ teams.workspace.get
            "teams.workspace.read": "teams.workspace.get",
            # agents.files.set ↔ agents.files.put
            "agents.files.set": "agents.files.put",
            # agent.identity.get ↔ agents.identity.get
            "agent.identity.get": "agents.identity.get",
        }
        for go_name, py_name in _alias_map.items():
            handler = method_router._handlers.get(py_name)
            if handler:
                method_router.register(go_name, handler)

    return method_router


_method_router: MethodRouter | None = None


def get_method_router() -> MethodRouter:
    global _method_router
    if _method_router is None:
        _method_router = build_router()
    return _method_router


async def _write_pump(client) -> None:
    """Drain the client's event queue and send events over WebSocket."""
    try:
        while True:
            try:
                event = await asyncio.wait_for(
                    client._event_queue.get(),
                    timeout=30.0,  # send ping-equivalent via timeout
                )
                await client.websocket.send_text(event.to_json())
            except asyncio.TimeoutError:
                # Keep-alive: send a ping or just continue
                try:
                    await client.websocket.send_text('{"type":"event","event":"ping"}')
                except Exception:
                    break
    except Exception:
        pass


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    manager = get_manager()
    remote = websocket.client.host if websocket.client else "unknown"
    client = await manager.connect(websocket, remote_addr=remote)

    logger.info("ws_connected", client_id=client.id, remote=remote)

    # Subscribe client to global event bus
    bus = get_bus()

    def _user_filter(event):
        # Broadcast if no user filter, or matches this client's user
        return not event.user_id or event.user_id == client.user_id

    event_queue = await bus.subscribe(client.id, _user_filter)

    # Write pump: forward bus events to client's queue
    async def _bus_forwarder():
        try:
            while True:
                event = await event_queue.get()
                from pyclaw.ws.protocol import make_event
                frame = make_event(event.name, event.payload, seq=client.next_seq())
                client.enqueue_event(frame)
        except asyncio.CancelledError:
            pass

    write_task = asyncio.create_task(_write_pump(client))
    bus_task = asyncio.create_task(_bus_forwarder())

    method_router = get_method_router()

    try:
        while True:
            raw = await websocket.receive_text()

            # Rate limiting
            if not _rate_limiter.allow(client.id):
                dummy_frame = parse_frame(raw)
                if dummy_frame:
                    await client.send_response(
                        error_response(dummy_frame.id, ERR_RATE_LIMITED, "rate limit exceeded")
                    )
                continue

            frame = parse_frame(raw)
            if frame is None:
                logger.warning("ws_invalid_frame", client_id=client.id)
                continue

            # Dispatch to method router
            asyncio.create_task(method_router.dispatch(client, frame))

    except WebSocketDisconnect:
        logger.info("ws_disconnected", client_id=client.id)
    except Exception as exc:
        logger.error("ws_error", client_id=client.id, error=str(exc))
    finally:
        # Cancel all active agent runs for this client
        for sess_key in list(client._active_runs.keys()):
            client.cancel_run(sess_key)

        # Cancel background tasks and wait for them to stop
        write_task.cancel()
        bus_task.cancel()
        await asyncio.gather(write_task, bus_task, return_exceptions=True)

        await bus.unsubscribe(client.id)
        await manager.disconnect(client.id)
        _rate_limiter.remove(client.id)

        logger.info("ws_cleanup_done", client_id=client.id)

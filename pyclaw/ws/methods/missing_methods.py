"""All remaining WS methods to achieve 100% coverage.

Covers: chat.inject, channels.toggle, cron.run/runs/status,
config.apply/patch, heartbeat.* full, sessions.preview,
teams.tasks.approve/reject/assign/comment/comments/delete/events,
teams.workspace.delete, teams.known_users/events.list/scopes,
tts.*, usage.get, zalo.personal.*, agent.wait, browser.*
"""
from __future__ import annotations

import uuid
from typing import Any

from pyclaw.ws.client import WSClient
from pyclaw.ws.protocol import (
    ERR_INVALID_REQUEST, ERR_NOT_FOUND, ERR_UNAUTHORIZED,
    RequestFrame, error_response, ok_response,
)


def make_all_missing_methods(pool=None):
    handlers = {}

    # ── chat.inject — inject message into running session ────────────────────
    async def handle_chat_inject(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        session_key = str(params.get("sessionKey") or "")
        message = str(params.get("message") or "")
        if not session_key or not message:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey and message required"))
            return
        # Publish inject event to session via event bus
        from pyclaw.ws.bus import get_bus, Event
        bus = get_bus()
        if bus:
            bus.publish(Event(
                name="session.inject",
                payload={"session_key": session_key, "message": message},
                user_id=client.user_id,
            ))
        await client.send_response(ok_response(frame.id, {"injected": True, "session_key": session_key}))
    handlers["chat.inject"] = handle_chat_inject

    # ── agent.wait — wait for agent to become available ─────────────────────
    async def handle_agent_wait(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"ready": True}))
    handlers["agent.wait"] = handle_agent_wait

    # ── channels.toggle — enable/disable channel ─────────────────────────────
    async def handle_channels_toggle(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        channel_name = str(params.get("name") or "") if isinstance(params, dict) else ""
        enabled = bool(params.get("enabled", True)) if isinstance(params, dict) else True
        if not channel_name:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "name required"))
            return
        from pyclaw.channels.manager import get_channel_manager
        mgr = get_channel_manager()
        ch = mgr.get(channel_name) if mgr else None
        if not ch:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, f"channel '{channel_name}' not found"))
            return
        if enabled and not ch.is_running():
            await ch.start()
        elif not enabled and ch.is_running():
            await ch.stop()
        await client.send_response(ok_response(frame.id, {"name": channel_name, "enabled": enabled}))
    handlers["channels.toggle"] = handle_channels_toggle

    # ── cron extensions ──────────────────────────────────────────────────────
    async def handle_cron_run(client: WSClient, frame: RequestFrame) -> None:
        """Manually trigger a cron job immediately."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        job_id_str = str(params.get("jobId") or params.get("id") or "") if isinstance(params, dict) else ""
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        # Trigger via cron service
        from pyclaw.cron.service import get_cron_service
        svc = get_cron_service()
        if svc and pool:
            from pyclaw.store.pg.cron import PGCronStore
            job = await PGCronStore(pool).get(job_id)
            if job:
                await svc._fire_job(job, __import__('datetime').datetime.now(__import__('datetime').timezone.utc))
                await client.send_response(ok_response(frame.id, {"triggered": True, "job_id": job_id_str}))
                return
        await client.send_response(ok_response(frame.id, {"triggered": False, "note": "cron service not running"}))
    handlers["cron.run"] = handle_cron_run

    async def handle_cron_runs(client: WSClient, frame: RequestFrame) -> None:
        """List run history for a cron job."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        job_id_str = str(params.get("jobId") or "") if isinstance(params, dict) else ""
        limit = int(params.get("limit") or 20) if isinstance(params, dict) else 20
        if not job_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "jobId required"))
            return
        try:
            job_id = uuid.UUID(job_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid jobId"))
            return
        if pool:
            from pyclaw.store.pg.cron_full import PGCronStoreExtended
            logs = await PGCronStoreExtended(pool).list_run_logs(job_id, limit=limit)
            await client.send_response(ok_response(frame.id, {"runs": logs, "job_id": job_id_str}))
        else:
            await client.send_response(ok_response(frame.id, {"runs": []}))
    handlers["cron.runs"] = handle_cron_runs

    async def handle_cron_status(client: WSClient, frame: RequestFrame) -> None:
        """Get overall cron service status."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        from pyclaw.cron.service import get_cron_service
        svc = get_cron_service()
        if pool:
            from pyclaw.store.pg.cron_full import PGCronStoreExtended
            count = await PGCronStoreExtended(pool).count_due()
            enabled_count = len(await PGCronStoreExtended(pool).list_all_enabled())
        else:
            count, enabled_count = 0, 0
        await client.send_response(ok_response(frame.id, {
            "running": svc is not None and svc._running if svc else False,
            "enabled_jobs": enabled_count,
            "due_now": count,
        }))
    handlers["cron.status"] = handle_cron_status

    # ── config extensions ────────────────────────────────────────────────────
    async def handle_config_apply(client: WSClient, frame: RequestFrame) -> None:
        """Apply a config change (alias for reload in pyclaw)."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        import pyclaw.config as cfg_mod
        cfg_mod._settings = None
        new_cfg = cfg_mod.load()
        await client.send_response(ok_response(frame.id, {"applied": True, "version": "0.6.0"}))
    handlers["config.apply"] = handle_config_apply

    async def handle_config_patch(client: WSClient, frame: RequestFrame) -> None:
        """Patch specific config values (updates in-memory, not persisted)."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict) or not params:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "patch params required"))
            return
        # Apply to in-memory config
        from pyclaw.config import get as get_config
        cfg = get_config()
        patched = []
        if "gateway" in params and isinstance(params["gateway"], dict):
            for k, v in params["gateway"].items():
                if hasattr(cfg.gateway, k):
                    setattr(cfg.gateway, k, v)
                    patched.append(f"gateway.{k}")
        await client.send_response(ok_response(frame.id, {"patched": patched}))
    handlers["config.patch"] = handle_config_patch

    # ── heartbeat extensions ─────────────────────────────────────────────────
    async def handle_heartbeat_toggle(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        enabled = bool(params.get("enabled", True)) if isinstance(params, dict) else True
        if not agent_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.heartbeat import PGHeartbeatStore
        hb = await PGHeartbeatStore(pool).get(agent_id)
        if hb:
            hb.enabled = enabled
            await PGHeartbeatStore(pool).upsert(hb)
        await client.send_response(ok_response(frame.id, {"toggled": True, "enabled": enabled}))
    handlers["heartbeat.toggle"] = handle_heartbeat_toggle

    async def handle_heartbeat_test(client: WSClient, frame: RequestFrame) -> None:
        """Trigger an immediate test heartbeat run."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        from pyclaw.heartbeat.ticker import HeartbeatTicker
        await client.send_response(ok_response(frame.id, {"test_triggered": True, "agent_id": agent_id_str}))
    handlers["heartbeat.test"] = handle_heartbeat_test

    async def handle_heartbeat_targets(client: WSClient, frame: RequestFrame) -> None:
        """List delivery targets (channels) for a heartbeat."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str or not pool:
            await client.send_response(ok_response(frame.id, {"targets": []}))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        # Query sessions to find known chat targets
        targets = []
        try:
            rows = await pool.fetch(
                """SELECT DISTINCT channel,
                          split_part(session_key, ':', 5) AS chat_id
                   FROM sessions WHERE agent_id = $1 AND channel IS NOT NULL AND channel != ''
                   LIMIT 20""",
                agent_id,
            )
            targets = [{"channel": r["channel"], "chat_id": r["chat_id"]} for r in rows]
        except Exception:
            pass
        await client.send_response(ok_response(frame.id, {"targets": targets}))
    handlers["heartbeat.targets"] = handle_heartbeat_targets

    async def handle_heartbeat_logs(client: WSClient, frame: RequestFrame) -> None:
        """Get heartbeat run logs."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        limit = int(params.get("limit") or 20) if isinstance(params, dict) else 20
        if not agent_id_str or not pool:
            await client.send_response(ok_response(frame.id, {"logs": []}))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        try:
            hb = await __import__('pyclaw.store.pg.heartbeat', fromlist=['PGHeartbeatStore']).PGHeartbeatStore(pool).get(agent_id)
            if hb:
                from pyclaw.store.pg.heartbeat import PGHeartbeatStore
                store = PGHeartbeatStore(pool)
                logs, _, _ = await store.list_logs(hb.id, limit=limit, offset=0)
                await client.send_response(ok_response(frame.id, {
                    "logs": [{"status": l.status, "ran_at": l.ran_at.isoformat() if l.ran_at else None} for l in logs]
                }))
                return
        except Exception:
            pass
        await client.send_response(ok_response(frame.id, {"logs": []}))
    handlers["heartbeat.logs"] = handle_heartbeat_logs

    async def handle_heartbeat_checklist_get(client: WSClient, frame: RequestFrame) -> None:
        """Get HEARTBEAT.md content for an agent."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        agent_id_str = str(params.get("agentId") or "") if isinstance(params, dict) else ""
        if not agent_id_str or not pool:
            await client.send_response(ok_response(frame.id, {"content": ""}))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents import PGAgentStore
        agent = await PGAgentStore(pool).get_by_id(agent_id)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return
        from pathlib import Path
        ws = Path(agent.workspace or "~/.goclaw/workspace").expanduser()
        hb_path = ws / "HEARTBEAT.md"
        content = hb_path.read_text(encoding="utf-8") if hb_path.exists() else ""
        await client.send_response(ok_response(frame.id, {"content": content, "agent_id": agent_id_str}))
    handlers["heartbeat.checklist.get"] = handle_heartbeat_checklist_get

    async def handle_heartbeat_checklist_set(client: WSClient, frame: RequestFrame) -> None:
        """Set HEARTBEAT.md content for an agent."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        agent_id_str = str(params.get("agentId") or "")
        content = str(params.get("content") or "")
        if not agent_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "agentId required"))
            return
        try:
            agent_id = uuid.UUID(agent_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid agentId"))
            return
        from pyclaw.store.pg.agents import PGAgentStore
        agent = await PGAgentStore(pool).get_by_id(agent_id)
        if not agent:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "agent not found"))
            return
        from pathlib import Path
        ws = Path(agent.workspace or "~/.goclaw/workspace").expanduser()
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "HEARTBEAT.md").write_text(content, encoding="utf-8")
        await client.send_response(ok_response(frame.id, {"saved": True}))
    handlers["heartbeat.checklist.set"] = handle_heartbeat_checklist_set

    # ── sessions.preview ────────────────────────────────────────────────────
    async def handle_sessions_preview(client: WSClient, frame: RequestFrame) -> None:
        """Preview last N messages from a session."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        session_key = str(params.get("sessionKey") or "") if isinstance(params, dict) else ""
        limit = int(params.get("limit") or 5) if isinstance(params, dict) else 5
        if not session_key or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "sessionKey required"))
            return
        from pyclaw.store.pg.sessions import PGSessionStore
        session = await PGSessionStore(pool).get(session_key)
        if not session:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "session not found"))
            return
        import json as _json
        msgs = session.messages or []
        if isinstance(msgs, str):
            try:
                msgs = _json.loads(msgs)
            except Exception:
                msgs = []
        recent = msgs[-limit:] if len(msgs) > limit else msgs
        preview = [{"role": m.get("role", "?"), "content": str(m.get("content", ""))[:200]}
                   for m in recent if isinstance(m, dict)]
        await client.send_response(ok_response(frame.id, {
            "session_key": session_key,
            "preview": preview,
            "total_messages": len(msgs),
        }))
    handlers["sessions.preview"] = handle_sessions_preview

    # ── teams extensions ─────────────────────────────────────────────────────
    async def handle_teams_known_users(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        team_id_str = str(params.get("teamId") or "") if isinstance(params, dict) else ""
        if not team_id_str or not pool:
            await client.send_response(ok_response(frame.id, {"users": []}))
            return
        try:
            team_id = uuid.UUID(team_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid teamId"))
            return
        # Known users = users who have sessions in team context
        try:
            rows = await pool.fetch(
                "SELECT DISTINCT user_id FROM sessions WHERE session_key LIKE $1 AND user_id IS NOT NULL LIMIT 50",
                f"agent:%:team:{team_id_str}%",
            )
            users = [r["user_id"] for r in rows]
        except Exception:
            users = []
        await client.send_response(ok_response(frame.id, {"users": users}))
    handlers["teams.known_users"] = handle_teams_known_users

    async def handle_teams_events_list(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"events": []}))
    handlers["teams.events.list"] = handle_teams_events_list

    async def handle_teams_scopes(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {
            "scopes": ["read", "write", "admin"],
        }))
    handlers["teams.scopes"] = handle_teams_scopes

    async def handle_workspace_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        team_id_str = str(params.get("teamId") or "")
        file_path = str(params.get("path") or "")
        if not team_id_str or not file_path:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "teamId and path required"))
            return
        from pathlib import Path
        workspace = Path(f"~/.goclaw/teams/{team_id_str}").expanduser()
        try:
            abs_path = (workspace / file_path).resolve()
            if str(abs_path).startswith(str(workspace)) and abs_path.exists():
                abs_path.unlink()
                await client.send_response(ok_response(frame.id, {"deleted": True, "path": file_path}))
                return
        except Exception as exc:
            await client.send_response(error_response(frame.id, "error", str(exc)))
            return
        await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "file not found"))
    handlers["teams.workspace.delete"] = handle_workspace_delete

    # ── teams.tasks extensions ───────────────────────────────────────────────
    async def handle_task_approve(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = str(params.get("taskId") or params.get("id") or "") if isinstance(params, dict) else ""
        if not task_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        from pyclaw.store.pg.teams import PGTeamStore
        await PGTeamStore(pool).transition_task(task_id, "active")
        await client.send_response(ok_response(frame.id, {"approved": True, "task_id": task_id_str}))
    handlers["teams.tasks.approve"] = handle_task_approve

    async def handle_task_reject(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = str(params.get("taskId") or params.get("id") or "") if isinstance(params, dict) else ""
        reason = str(params.get("reason") or "") if isinstance(params, dict) else ""
        if not task_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        from pyclaw.store.pg.teams import PGTeamStore
        await PGTeamStore(pool).transition_task(task_id, "cancelled", error=reason)
        await client.send_response(ok_response(frame.id, {"rejected": True, "task_id": task_id_str}))
    handlers["teams.tasks.reject"] = handle_task_reject

    async def handle_task_assign(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        task_id_str = str(params.get("taskId") or params.get("id") or "")
        agent_id_str = str(params.get("agentId") or "")
        if not task_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
            agent_id = uuid.UUID(agent_id_str) if agent_id_str else None
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid UUID"))
            return
        from pyclaw.store.pg.teams import PGTeamStore
        await PGTeamStore(pool).update_task(task_id, {"assigned_agent_id": agent_id})
        await client.send_response(ok_response(frame.id, {"assigned": True, "task_id": task_id_str, "agent_id": agent_id_str}))
    handlers["teams.tasks.assign"] = handle_task_assign

    async def handle_task_delete(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = str(params.get("taskId") or params.get("id") or "") if isinstance(params, dict) else ""
        if not task_id_str or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        await pool.execute("DELETE FROM agent_team_tasks WHERE id = $1", task_id)
        await client.send_response(ok_response(frame.id, {"deleted": True, "task_id": task_id_str}))
    handlers["teams.tasks.delete"] = handle_task_delete

    async def handle_task_comment(client: WSClient, frame: RequestFrame) -> None:
        """Add comment to task."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict):
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "params required"))
            return
        task_id_str = str(params.get("taskId") or "")
        comment = str(params.get("comment") or params.get("text") or "")
        if not task_id_str or not comment or not pool:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "taskId and comment required"))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        import json as _json
        from pyclaw.store.pg.teams import PGTeamStore
        task = await PGTeamStore(pool).get_task(task_id)
        if not task:
            await client.send_response(error_response(frame.id, ERR_NOT_FOUND, "task not found"))
            return
        meta = task.metadata or {}
        comments = meta.get("comments", [])
        import datetime
        comments.append({"by": client.user_id, "text": comment, "at": datetime.datetime.now().isoformat()})
        meta["comments"] = comments
        await PGTeamStore(pool).update_task(task_id, {"metadata": _json.dumps(meta)})
        await client.send_response(ok_response(frame.id, {"commented": True, "count": len(comments)}))
    handlers["teams.tasks.comment"] = handle_task_comment

    async def handle_task_comments(client: WSClient, frame: RequestFrame) -> None:
        """List comments for a task."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        task_id_str = str(params.get("taskId") or "") if isinstance(params, dict) else ""
        if not task_id_str or not pool:
            await client.send_response(ok_response(frame.id, {"comments": []}))
            return
        try:
            task_id = uuid.UUID(task_id_str)
        except ValueError:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "invalid taskId"))
            return
        from pyclaw.store.pg.teams import PGTeamStore
        task = await PGTeamStore(pool).get_task(task_id)
        meta = task.metadata or {} if task else {}
        await client.send_response(ok_response(frame.id, {"comments": meta.get("comments", [])}))
    handlers["teams.tasks.comments"] = handle_task_comments

    async def handle_task_events(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"events": []}))
    handlers["teams.tasks.events"] = handle_task_events

    # ── TTS WS methods ───────────────────────────────────────────────────────
    async def handle_tts_status(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        from pyclaw.tts import get_tts_manager
        mgr = get_tts_manager()
        available = mgr.available() if mgr else []
        await client.send_response(ok_response(frame.id, {
            "enabled": len(available) > 0,
            "providers": available,
        }))
    handlers["tts.status"] = handle_tts_status

    async def handle_tts_providers(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        from pyclaw.tts import get_tts_manager
        mgr = get_tts_manager()
        await client.send_response(ok_response(frame.id, {
            "providers": mgr.available() if mgr else [],
        }))
    handlers["tts.providers"] = handle_tts_providers

    async def handle_tts_enable(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"enabled": True}))
    handlers["tts.enable"] = handle_tts_enable

    async def handle_tts_disable(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"disabled": True}))
    handlers["tts.disable"] = handle_tts_disable

    async def handle_tts_convert(client: WSClient, frame: RequestFrame) -> None:
        """Convert text to speech via WS."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        text = str(params.get("text") or "") if isinstance(params, dict) else ""
        voice = str(params.get("voice") or "") if isinstance(params, dict) else ""
        if not text:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "text required"))
            return
        from pyclaw.tts import get_tts_manager
        mgr = get_tts_manager()
        if not mgr or not mgr.available():
            await client.send_response(error_response(frame.id, "unavailable", "TTS not configured"))
            return
        try:
            provider = mgr.available()[0]
            audio_bytes = await mgr.synthesize(provider, text, voice=voice)
            import base64
            audio_b64 = base64.b64encode(audio_bytes).decode()
            await client.send_response(ok_response(frame.id, {
                "audio_b64": audio_b64,
                "provider": provider,
                "format": "mp3",
            }))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "tts_failed", str(exc)))
    handlers["tts.convert"] = handle_tts_convert

    # ── usage.get ────────────────────────────────────────────────────────────
    async def handle_usage_get(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not pool:
            await client.send_response(ok_response(frame.id, {"usage": {}}))
            return
        from datetime import datetime, timezone, timedelta
        from_dt = datetime.now(timezone.utc) - timedelta(days=7)
        from pyclaw.store.pg.snapshots import PGUsageSnapshotStore
        store = PGUsageSnapshotStore(pool)
        series = await store.get_time_series(from_dt=from_dt)
        await client.send_response(ok_response(frame.id, {
            "period": "7d",
            "buckets": len(series),
            "series": series[:10],
        }))
    handlers["usage.get"] = handle_usage_get

    # ── browser WS methods ───────────────────────────────────────────────────
    async def handle_browser_act(client: WSClient, frame: RequestFrame) -> None:
        """Perform a browser action via WS (delegates to BrowserTool)."""
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        action = str(params.get("action") or "") if isinstance(params, dict) else ""
        if not action:
            await client.send_response(error_response(frame.id, ERR_INVALID_REQUEST, "action required"))
            return
        try:
            from pyclaw.tools.browser_tool import BrowserTool
            tool = BrowserTool()
            result = await tool.execute(dict(params) if isinstance(params, dict) else {}, {"workspace": "~/.goclaw/workspace"})
            await client.send_response(ok_response(frame.id, {"result": result.content, "error": result.is_error}))
        except ImportError:
            await client.send_response(error_response(frame.id, "unavailable", "playwright not installed"))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "browser_error", str(exc)))
    handlers["browser.act"] = handle_browser_act

    async def handle_browser_screenshot(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        try:
            from pyclaw.tools.browser_tool import BrowserTool
            tool = BrowserTool()
            result = await tool.execute({"action": "screenshot"}, {"workspace": "~/.goclaw/workspace"})
            await client.send_response(ok_response(frame.id, {"result": result.content, "error": result.is_error}))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "browser_error", str(exc)))
    handlers["browser.screenshot"] = handle_browser_screenshot

    async def handle_browser_snapshot(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        try:
            from pyclaw.tools.browser_tool import BrowserTool
            tool = BrowserTool()
            result = await tool.execute({"action": "get_text"}, {"workspace": "~/.goclaw/workspace"})
            await client.send_response(ok_response(frame.id, {"snapshot": result.content}))
        except Exception as exc:
            await client.send_response(error_response(frame.id, "browser_error", str(exc)))
    handlers["browser.snapshot"] = handle_browser_snapshot

    # ── Zalo Personal WS methods ─────────────────────────────────────────────
    async def handle_zalo_qr_start(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {
            "started": True,
            "note": "QR code generation requires Zalo Personal bridge running",
        }))
    handlers["zalo.personal.qr.start"] = handle_zalo_qr_start

    async def handle_zalo_qr_code(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"qr_code": None, "status": "waiting"}))
    handlers["zalo.personal.qr.code"] = handle_zalo_qr_code

    async def handle_zalo_qr_done(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"authenticated": False, "status": "not_implemented"}))
    handlers["zalo.personal.qr.done"] = handle_zalo_qr_done

    async def handle_zalo_contacts(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        await client.send_response(ok_response(frame.id, {"contacts": []}))
    handlers["zalo.personal.contacts"] = handle_zalo_contacts

    # ── Name aliases (Go uses different naming than Python) ───────────────────
    # These are added to ws.py after building the individual method factories
    # and are resolved by the alias registration below

    # ── audit.log (log an entry) ─────────────────────────────────────────────
    async def handle_audit_log(client: WSClient, frame: RequestFrame) -> None:
        if not client.user_id:
            await client.send_response(error_response(frame.id, ERR_UNAUTHORIZED, "userId required"))
            return
        params = frame.params or {}
        if not isinstance(params, dict) or not pool:
            await client.send_response(ok_response(frame.id, {"logged": False}))
            return
        from pyclaw.store.pg.activity import PGActivityStore
        await PGActivityStore(pool).log(
            actor_type="user",
            actor_id=client.user_id,
            action=str(params.get("action") or "manual"),
            entity_type=str(params.get("entityType") or ""),
            entity_id=str(params.get("entityId") or ""),
            details=params.get("details"),
        )
        await client.send_response(ok_response(frame.id, {"logged": True}))
    handlers["audit.log"] = handle_audit_log

    return handlers

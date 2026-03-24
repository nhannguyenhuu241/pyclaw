"""PyClaw CLI — Typer-based command interface.

Commands:
    pyclaw              Run the gateway server (default)
    pyclaw serve        Explicit serve command
    pyclaw onboard      Interactive setup wizard
    pyclaw migrate      DB migrations (up/down)
    pyclaw agent        Agent management
    pyclaw doctor       Health check
    pyclaw version      Show version
    pyclaw channels     Channel status
    pyclaw cron         Cron job management
    pyclaw skills       Skill listing
    pyclaw sessions     Session listing
"""
from __future__ import annotations

import asyncio
import sys
from typing import Annotated, Optional

try:
    import typer
except ImportError:
    print("typer not installed — pip install typer")
    sys.exit(1)

app = typer.Typer(
    name="pyclaw",
    help="GoClaw Python Gateway — Strangler Fig migration",
    no_args_is_help=False,
)

agent_app = typer.Typer(help="Manage agents")
cron_app = typer.Typer(help="Manage cron jobs")
sessions_app = typer.Typer(help="Manage sessions")
skills_app = typer.Typer(help="Manage skills")

app.add_typer(agent_app, name="agent")
app.add_typer(cron_app, name="cron")
app.add_typer(sessions_app, name="sessions")
app.add_typer(skills_app, name="skills")


# ── serve ─────────────────────────────────────────────────────────────────────

@app.callback(invoke_without_command=True)
def default(ctx: typer.Context) -> None:
    """Run the PyClaw gateway server (default command)."""
    if ctx.invoked_subcommand is None:
        serve()


@app.command("serve")
def serve(
    host: Annotated[str, typer.Option("--host", help="Bind host")] = "",
    port: Annotated[int, typer.Option("--port", help="Bind port")] = 0,
) -> None:
    """Run the PyClaw gateway server."""
    import uvicorn
    from pyclaw.config import get as get_config
    from pyclaw.logging_config import configure as configure_logging

    configure_logging()
    cfg = get_config()
    h = host or cfg.gateway.host
    p = port or cfg.gateway.port
    typer.echo(f"Starting PyClaw gateway on {h}:{p}")
    uvicorn.run("pyclaw.main:app", host=h, port=p, log_level="info", access_log=True)


# ── onboard ───────────────────────────────────────────────────────────────────

@app.command("onboard")
def onboard() -> None:
    """Interactive setup wizard — configure DB, encryption key, first agent."""
    typer.echo("=== PyClaw Onboard Wizard ===\n")

    # DB DSN
    dsn = typer.prompt("PostgreSQL DSN", default="postgresql://localhost/goclaw")
    enc_key = typer.prompt("Encryption key (32+ chars)", hide_input=True, default="")
    token = typer.prompt("Gateway token (leave blank for open access)", default="")

    import os
    from pathlib import Path

    env_path = Path(".env.local")
    lines = []
    if env_path.exists():
        lines = env_path.read_text().splitlines()

    def _set(lines: list, key: str, val: str) -> list:
        lines = [l for l in lines if not l.startswith(f"{key}=")]
        if val:
            lines.append(f"{key}={val}")
        return lines

    lines = _set(lines, "GOCLAW_POSTGRES_DSN", dsn)
    lines = _set(lines, "GOCLAW_ENCRYPTION_KEY", enc_key)
    lines = _set(lines, "GOCLAW_GATEWAY_TOKEN", token)

    env_path.write_text("\n".join(lines) + "\n")
    env_path.chmod(0o600)  # restrict: secrets inside
    typer.echo(f"\n✓ Wrote {env_path} (mode 600)")
    typer.echo("\nRun: source .env.local && pyclaw migrate up && pyclaw serve")


# ── migrate ───────────────────────────────────────────────────────────────────

@app.command("migrate")
def migrate(
    direction: Annotated[str, typer.Argument(help="up or down")] = "up",
    steps: Annotated[int, typer.Option("--steps", help="Number of steps")] = 0,
) -> None:
    """Run database migrations."""
    typer.echo(f"Running migrations: {direction}" + (f" ({steps} steps)" if steps else ""))
    typer.echo("Note: PyClaw shares the same PostgreSQL schema as GoClaw Go.")
    typer.echo("Use the Go migration tool: ./goclaw migrate up")
    typer.echo("Or run raw SQL from migrations/ directory.")


# ── doctor ────────────────────────────────────────────────────────────────────

@app.command("doctor")
def doctor() -> None:
    """Health check — verify DB, config, and dependencies."""
    import importlib
    import os

    checks: list[tuple[str, bool, str]] = []

    # Config
    try:
        from pyclaw.config import get as get_config
        cfg = get_config()
        checks.append(("config", True, "loaded"))
    except Exception as exc:
        checks.append(("config", False, str(exc)))

    # DB connectivity
    async def _check_db():
        try:
            import asyncpg
            dsn = os.environ.get("GOCLAW_POSTGRES_DSN", "")
            if not dsn:
                return False, "GOCLAW_POSTGRES_DSN not set"
            pool = await asyncpg.create_pool(dsn, min_size=1, max_size=1, command_timeout=5)
            await pool.fetchval("SELECT 1")
            await pool.close()
            return True, "connected"
        except Exception as exc:
            return False, str(exc)

    ok, msg = asyncio.run(_check_db())
    checks.append(("postgresql", ok, msg))

    # Optional deps
    for pkg in ["croniter", "websockets", "typer"]:
        try:
            importlib.import_module(pkg)
            checks.append((pkg, True, "installed"))
        except ImportError:
            checks.append((pkg, False, "not installed"))

    # Print results
    typer.echo("\n=== PyClaw Doctor ===")
    all_ok = True
    for name, ok, msg in checks:
        status = "✓" if ok else "✗"
        color = typer.colors.GREEN if ok else typer.colors.RED
        typer.secho(f"  {status} {name:<20} {msg}", fg=color)
        if not ok:
            all_ok = False

    typer.echo()
    if all_ok:
        typer.secho("All checks passed ✓", fg=typer.colors.GREEN)
    else:
        typer.secho("Some checks failed. See above.", fg=typer.colors.YELLOW)
        raise typer.Exit(1)


# ── version ───────────────────────────────────────────────────────────────────

@app.command("version")
def version() -> None:
    """Show PyClaw version."""
    typer.echo("pyclaw 0.5.0 (Wave 5 — Supporting Systems)")


# ── channels ─────────────────────────────────────────────────────────────────

@app.command("channels")
def channels_status() -> None:
    """Show configured channels and their status."""
    from pyclaw.channels.manager import get_channel_manager
    mgr = get_channel_manager()
    if not mgr:
        typer.echo("Channel manager not initialized (server not running)")
        return
    status = mgr.status()
    if not status:
        typer.echo("No channels configured")
        return
    typer.echo(f"{'Channel':<20} {'Type':<15} {'Running'}")
    typer.echo("-" * 45)
    for name, info in status.items():
        running = "✓" if info.get("running") else "✗"
        typer.echo(f"{name:<20} {info.get('type','?'):<15} {running}")


# ── agent sub-commands ────────────────────────────────────────────────────────

@agent_app.command("list")
def agent_list(
    owner: Annotated[str, typer.Option("--owner", help="Owner ID")] = "",
) -> None:
    """List agents."""
    async def _run():
        try:
            import asyncpg, os
            dsn = os.environ.get("GOCLAW_POSTGRES_DSN", "")
            if not dsn:
                typer.echo("GOCLAW_POSTGRES_DSN not set")
                return
            pool = await asyncpg.create_pool(dsn, min_size=1, max_size=1)
            from pyclaw.store.pg.agents import PGAgentStore
            store = PGAgentStore(pool)
            agents = await store.list(owner or "")
            await pool.close()
            if not agents:
                typer.echo("No agents found")
                return
            typer.echo(f"{'Key':<20} {'Name':<25} {'Provider':<15} {'Type'}")
            typer.echo("-" * 70)
            for a in agents:
                typer.echo(f"{a.agent_key:<20} {a.name:<25} {a.provider:<15} {a.agent_type}")
        except Exception as exc:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED)
    asyncio.run(_run())


# ── cron sub-commands ─────────────────────────────────────────────────────────

@cron_app.command("list")
def cron_list(
    agent_id: Annotated[str, typer.Option("--agent", help="Agent ID")] = "",
) -> None:
    """List cron jobs."""
    typer.echo("Use /v1/cron endpoint or connect via WebSocket to manage cron jobs.")


# ── sessions sub-commands ────────────────────────────────────────────────────

@sessions_app.command("list")
def sessions_list(
    limit: Annotated[int, typer.Option("--limit")] = 20,
) -> None:
    """List recent sessions."""
    async def _run():
        try:
            import asyncpg, os
            dsn = os.environ.get("GOCLAW_POSTGRES_DSN", "")
            if not dsn:
                typer.echo("GOCLAW_POSTGRES_DSN not set")
                return
            pool = await asyncpg.create_pool(dsn, min_size=1, max_size=1)
            rows = await pool.fetch(
                "SELECT session_key, agent_id, user_id, updated_at FROM sessions ORDER BY updated_at DESC LIMIT $1",
                limit,
            )
            await pool.close()
            if not rows:
                typer.echo("No sessions found")
                return
            typer.echo(f"{'Session Key':<35} {'User':<20} {'Updated'}")
            typer.echo("-" * 75)
            for r in rows:
                typer.echo(f"{r['session_key'][:34]:<35} {(r['user_id'] or '')[:19]:<20} {r['updated_at']}")
        except Exception as exc:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED)
    asyncio.run(_run())


# ── skills sub-commands ───────────────────────────────────────────────────────

@skills_app.command("list")
def skills_list(
    dir: Annotated[str, typer.Option("--dir", help="Skills directory")] = "skills/",
) -> None:
    """List skills from directory."""
    from pyclaw.skills.loader import SkillLoader
    loader = SkillLoader(dir)
    loaded = loader.load_all()
    if not loaded:
        typer.echo(f"No skills found in {dir}")
        return
    typer.echo(f"{'Slug':<25} {'Name':<25} {'Version'}")
    typer.echo("-" * 55)
    for s in loaded:
        typer.echo(f"{s.slug:<25} {s.name:<25} {s.version}")


def main():
    app()

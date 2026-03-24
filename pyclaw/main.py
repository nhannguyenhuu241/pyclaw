"""PyClaw — GoClaw Python Gateway (Phase 9: HTTP API Completeness).

Entry point: uvicorn pyclaw.main:app
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

from pyclaw import db as db_module
from pyclaw.config import get as get_config
from pyclaw.logging_config import configure as configure_logging, get_logger
from pyclaw.routes.agents import router as agents_router
from pyclaw.routes.chat import router as chat_router
from pyclaw.routes.sessions import router as sessions_router
from pyclaw.routes.skills import router as skills_router
from pyclaw.routes.ws import router as ws_router
# Phase 9: new HTTP route files
from pyclaw.routes.providers import router as providers_router
from pyclaw.routes.api_keys import router as api_keys_router
from pyclaw.routes.channel_instances import router as channel_instances_router
from pyclaw.routes.tenants import router as tenants_router
from pyclaw.routes.memory import router as memory_router
from pyclaw.routes.knowledge_graph import router as kg_router
from pyclaw.routes.mcp import router as mcp_router
from pyclaw.routes.traces import router as traces_router
from pyclaw.routes.usage import router as usage_router
from pyclaw.routes.audit import router as audit_router
from pyclaw.routes.contacts import router as contacts_router
# Phase 15: new HTTP route files
from pyclaw.routes.files import router as files_router
from pyclaw.routes.wake import router as wake_router
from pyclaw.routes.media import router as media_router
from pyclaw.routes.pending_messages import router as pending_messages_router
from pyclaw.routes.summoner import router as summoner_router
from pyclaw.routes.tools import router as tools_router
from pyclaw.routes.secure_cli import router as secure_cli_router
from pyclaw.routes.agents_sharing import router as agents_sharing_router
from pyclaw.routes.skills_upload import router as skills_upload_router
from pyclaw.routes.file_token import router as file_token_router
# Phases 22-25: new route files
from pyclaw.routes.oauth import router as oauth_router
from pyclaw.routes.webhooks import router as webhooks_router
from pyclaw.routes.provider_models import router as provider_models_router
# Phases 36-46+: new route files
from pyclaw.routes.agents_identity import router as agents_identity_router
from pyclaw.routes.agents_context import router as agents_context_router
# 100% HTTP coverage — round 1
from pyclaw.routes.activity import router as activity_router
from pyclaw.routes.agents_instances import router as agents_instances_router
from pyclaw.routes.mcp_requests import router as mcp_requests_router
from pyclaw.routes.packages import router as packages_router
from pyclaw.routes.teams_http import router as teams_http_router
# 100% HTTP coverage — round 2
from pyclaw.routes.contacts_merge import router as contacts_merge_router
from pyclaw.routes.mcp_full import router as mcp_full_router
from pyclaw.routes.skills_grants import router as skills_grants_router
from pyclaw.routes.storage import router as storage_router
from pyclaw.routes.channel_writers import router as channel_writers_router
from pyclaw.routes.agents_extended import router as agents_extended_router
from pyclaw.routes.tools_builtin import router as tools_builtin_router
from pyclaw.routes.traces_full import router as traces_full_router
from pyclaw.routes.usage_full import router as usage_full_router
from pyclaw.routes.cli_credentials import router as cli_credentials_router
from pyclaw.routes.misc_routes import router as misc_routes_router
# 100% HTTP coverage — round 3 (final)
from pyclaw.routes.openapi_docs import router as openapi_docs_router
from pyclaw.routes.tools_invoke import router as tools_invoke_router
from pyclaw.routes.responses import router as responses_router
from pyclaw.ws.bus import init_bus
from pyclaw.ws.client import init_manager

logger = get_logger("pyclaw.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    cfg = get_config()
    logger.info("pyclaw starting", host=cfg.gateway.host, port=cfg.gateway.port)

    pool = None
    if cfg.database.postgres_dsn:
        await db_module.init()
        pool = db_module.get()
        logger.info("db pool initialized")
    else:
        logger.warning("GOCLAW_POSTGRES_DSN not set — DB features disabled")

    # Initialize WebSocket infrastructure
    init_bus()
    init_manager()
    logger.info("ws bus and connection manager initialized")

    # Initialize channel manager
    from pyclaw.channels.manager import init_channel_manager
    channel_mgr = init_channel_manager()
    logger.info("channel manager initialized")

    # Initialize cron service (only when DB available)
    cron_svc = None
    if pool:
        from pyclaw.cron.service import init_cron_service, make_default_job_handler
        enc_key = cfg.encryption_key
        job_handler = make_default_job_handler(pool, enc_key)
        cron_svc = init_cron_service(pool, job_handler)
        cron_svc.start()
        logger.info("cron service started")

    # Start channels (populated from DB config or env in future waves)
    await channel_mgr.start_all()

    yield

    # Graceful shutdown
    if cron_svc:
        await cron_svc.stop()
    await channel_mgr.stop_all()
    await db_module.close()
    logger.info("pyclaw shutdown")


app = FastAPI(
    title="PyClaw Gateway",
    version="0.5.0",
    description="GoClaw Python — Full feature parity",
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Mount routers
app.include_router(agents_router)
app.include_router(sessions_router)
app.include_router(skills_router)
app.include_router(chat_router)
app.include_router(ws_router)           # WebSocket at /ws
# Phase 9: new routes
app.include_router(providers_router)
app.include_router(api_keys_router)
app.include_router(channel_instances_router)
app.include_router(tenants_router)
app.include_router(memory_router)
app.include_router(kg_router)
app.include_router(mcp_router)
app.include_router(traces_router)
app.include_router(usage_router)
app.include_router(audit_router)
app.include_router(contacts_router)
# Phase 15: new routes
app.include_router(files_router)
app.include_router(wake_router)
app.include_router(media_router)
app.include_router(pending_messages_router)
app.include_router(summoner_router)
app.include_router(tools_router)
app.include_router(secure_cli_router)
app.include_router(agents_sharing_router)
app.include_router(skills_upload_router)
app.include_router(file_token_router)
# Phases 22-25: new routes
app.include_router(oauth_router)
app.include_router(webhooks_router)
app.include_router(provider_models_router)
# Phases 36-46+: new routes (100% HTTP coverage)
app.include_router(agents_identity_router)
app.include_router(agents_context_router)
app.include_router(activity_router)
app.include_router(agents_instances_router)
app.include_router(mcp_requests_router)
app.include_router(packages_router)
app.include_router(teams_http_router)
# Round 2 routes
app.include_router(contacts_merge_router)
app.include_router(mcp_full_router)
app.include_router(skills_grants_router)
app.include_router(storage_router)
app.include_router(channel_writers_router)
app.include_router(agents_extended_router)
app.include_router(tools_builtin_router)
app.include_router(traces_full_router)
app.include_router(usage_full_router)
app.include_router(cli_credentials_router)
app.include_router(misc_routes_router)
# 100% HTTP coverage — round 3 (final)
app.include_router(openapi_docs_router)
app.include_router(tools_invoke_router)
app.include_router(responses_router)


@app.get("/health", tags=["system"])
async def health() -> dict:
    """Health check — returns 200 if server is up."""
    return {"status": "ok", "service": "pyclaw", "version": "0.6.0"}


@app.get("/", include_in_schema=False)
async def root() -> dict:
    return {"service": "pyclaw", "docs": "/docs"}


def run() -> None:
    cfg = get_config()
    uvicorn.run(
        "pyclaw.main:app",
        host=cfg.gateway.host,
        port=cfg.gateway.port,
        log_level="info",
        access_log=True,
    )


if __name__ == "__main__":
    run()

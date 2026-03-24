# PyClaw — GoClaw Python Strangler Fig

FastAPI service implementing the Go→Python migration for GoClaw. Runs on port 18791. Waves 1–3 implemented: HTTP API, agent loop with LLM providers, WebSocket RPC gateway, streaming. Wave 4 adds async scheduler, cron jobs, and multi-channel bot integrations (Telegram, Discord, Slack, Feishu/Lark, WhatsApp, Zalo).

## Quick Start

```bash
# Setup venv
cd pyclaw
python3 -m venv .venv && source .venv/bin/activate

# Install with dev dependencies
pip install -e ".[dev]"

# Set environment variables
export GOCLAW_POSTGRES_DSN="postgres://user:password@localhost:5432/goclaw"
export GOCLAW_GATEWAY_TOKEN="your-secret-token"
export GOCLAW_ENCRYPTION_KEY="your-32-byte-hex-key"

# Run
uvicorn pyclaw.main:app --host 0.0.0.0 --port 18791
```

Or use the built-in script:
```bash
pyclaw  # runs uvicorn with defaults
```

## Docker (Wave 1)

Bring up the full stack with PostgreSQL + PyClaw:

```bash
docker compose -f docker-compose.yml \
               -f docker-compose.postgres.yml \
               -f docker-compose.pyclaw.yml up -d
```

Access via **nginx on port 18800** (gateway proxy). FastAPI docs available at `http://localhost:18791/docs` (direct).

## Wave 4 Features

**Async Scheduler** — Lane-based concurrency with 4 lanes: `main` (user requests), `subagent` (nested agents), `team` (team operations), `cron` (scheduled jobs). Per-session serial execution via `asyncio.Lock`.

**Cron Service** — Background job scheduler scanning `cron_jobs` DB table. Uses `croniter` to compute next run times. Fires jobs via agent loop, logs results to `cron_run_logs`.

**Channel Manager** — Bot integration framework for:
- **Telegram** — Long-polling via Bot API
- **Discord** — Slash commands + message reactions
- **Slack** — Web API + incoming webhooks
- **Feishu/Lark** — Card messages + tenant token refresh
- **WhatsApp** — Cloud API (webhook-based)
- **Zalo OA** — Official Account API
- **Zalo Personal** — WebSocket bridge for personal chats

**Format Converters** — Markdown to platform-native formatting:
- Telegram HTML (`<b>`, `<i>`, `<code>`, `<pre>`)
- Slack mrkdwn (`*bold*`, `_italic_`, `` `code` ``)
- Discord markdown with smart code blocks
- Feishu rich text with links + @mentions
- Safe chunking for platform message limits

## Wave 1–3 Endpoints (Python)

| Method | Endpoint | Purpose | Status |
|--------|----------|---------|--------|
| `GET` | `/health` | Liveness probe | ✅ Implemented |
| `GET` | `/v1/agents` | List agents | ✅ Implemented |
| `POST` | `/v1/agents` | Create agent | ✅ Implemented |
| `PUT` | `/v1/agents/{id}` | Update agent | ✅ Implemented |
| `DELETE` | `/v1/agents/{id}` | Delete agent | ✅ Implemented |
| `GET` | `/v1/sessions` | List sessions | ✅ Implemented |
| `GET` | `/v1/skills` | List skills | ✅ Implemented |
| `POST` | `/v1/chat/completions` | Chat completion | ⚠️ 501 stub (Wave 2) |

## Testing

```bash
pytest tests/ -v                    # Run all tests
pytest tests/ -k test_agents -v     # Run specific tests
pytest tests/ --tb=short            # Short traceback format
```

## Environment Variables

| Variable | Purpose | Required | Default |
|----------|---------|----------|---------|
| `GOCLAW_POSTGRES_DSN` | PostgreSQL connection string | Yes | — |
| `GOCLAW_GATEWAY_TOKEN` | Authentication token for gateway requests | Yes | — |
| `GOCLAW_ENCRYPTION_KEY` | 32-byte hex key for AES-256-GCM | Yes | — |
| `GOCLAW_CONFIG` | Path to JSON5 config file | No | `config.json5` |
| `GOCLAW_PYTHON_PORT` | Port to listen on | No | `18791` |
| `GOCLAW_LOG_LEVEL` | structlog level | No | `info` |

Load from `.env` with `python-dotenv`:
```bash
# .env
GOCLAW_POSTGRES_DSN=postgres://localhost:5432/goclaw
GOCLAW_GATEWAY_TOKEN=dev-token
GOCLAW_ENCRYPTION_KEY=0123456789abcdef0123456789abcdef
```

## Project Structure

```
pyclaw/
├── main.py                  # App startup, lifespan (DB, scheduler, channels, cron)
├── agent/                   # Agent loop (think→act→observe), router, resolver
├── channels/                # Channel ABC, manager, platform integrations
│   ├── protocol.py          # Base Channel class + enums
│   ├── manager.py           # Lifecycle + dispatch
│   ├── format.py            # Markdown converters (Telegram, Slack, Discord, etc.)
│   ├── telegram.py, discord.py, slack.py, feishu.py, whatsapp.py, zalo_oa.py, zalo_personal.py
├── cron/                    # Cron job service, job scanning, croniter integration
├── scheduler/               # Lane-based async executor (main/subagent/team/cron lanes)
├── providers/               # LLM providers: OpenAI-compat, Anthropic, DashScope, OLLaMA
├── routes/                  # HTTP handlers (agents, sessions, skills, chat, ws)
├── store/                   # PostgreSQL queries (agents, sessions, skills, etc.)
├── ws/                      # WebSocket RPC: bus, client manager, frame protocol
├── tools/                   # Tool registry (filesystem, exec, web, subagent bridge)
├── db.py                    # asyncpg pool lifecycle
├── config.py                # Settings from env/JSON5
└── context.py               # Request context (user, agent, locale, etc.)
tests/
├── test_wave*.py            # Unit + integration tests per wave
└── conftest.py              # pytest fixtures
```

## Wave Completion Status

- **Wave 1** ✅ → CRUD for agents/sessions/skills + HTTP API + PostgreSQL
- **Wave 2** ✅ → Agent loop (think→act→observe) + `/v1/chat/completions` implementation
- **Wave 3** ✅ → WebSocket gateway (RPC), streaming, real-time events
- **Wave 4** ✅ → Async scheduler (4 lanes), cron jobs, 7 channel integrations (Telegram, Discord, Slack, Feishu, WhatsApp, Zalo OA/Personal), format converters
- **Future** 🔮 → Tool bridging, MCP, full parity with Go gateway

## Development Tips

- **Hot reload:** Install `watchfiles` and run `watchmedo auto-restart -d pyclaw -p '*.py' -- uvicorn pyclaw.main:app --reload`
- **Database schema:** Use Go gateway's migrations (`migrations/`) — PyClaw reads schema as-is
- **Encryption:** `GOCLAW_ENCRYPTION_KEY` must be exactly 32 bytes (hex-encoded: 64 chars). Generate with `openssl rand -hex 16`
- **Logging:** Uses `structlog` with JSON output. Configure level via `GOCLAW_LOG_LEVEL`

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `PostgreSQL connection refused` | Check `GOCLAW_POSTGRES_DSN` and ensure `docker compose` started PostgreSQL |
| `INVALID_ENCRYPTION_KEY` | Key must be 32 bytes hex; use `openssl rand -hex 16` |
| `401 Unauthorized` | Check `GOCLAW_GATEWAY_TOKEN` matches Go gateway config |
| `Cannot find module pyclaw` | Ensure `pip install -e .` ran with `-e` (editable) |

## Next Steps

- Review [`docs/`](../docs/) for architecture & Wave 2 spec
- Run `pytest tests/ -v` to validate setup
- Check Go gateway logs for integration issues: `docker compose logs goclaw`

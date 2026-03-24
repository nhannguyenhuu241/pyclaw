# PyClaw Wave 4: Async Scheduler, Cron Jobs, and Multi-Channel Bots

## Overview

Wave 4 completes the core infrastructure for asynchronous job scheduling, background cron execution, and multi-platform bot integrations. The implementation uses:

- **Lane-based async scheduler** — Concurrency control with 4 priority lanes
- **Cron service** — PostgreSQL-backed job scanning with `croniter` scheduling
- **Channel manager** — Unified bot framework for 7 messaging platforms
- **Format converters** — Platform-native markdown rendering

## Async Scheduler (`pyclaw/scheduler/`)

The scheduler enforces per-session serial execution while supporting concurrent requests across multiple sessions via 4 priority lanes.

### Architecture

```
Lane System:
├── main (priority 0)      — User-initiated requests, high latency tolerance
├── subagent (priority 1)  — Nested agent calls, medium latency
├── team (priority 2)      — Team operations, medium latency
└── cron (priority 3)      — Scheduled jobs, background execution

Per-session Serial Lock:
├── AsyncLock per session prevents concurrent agent runs
├── Ensures memory consistency, prevents race conditions
└── Allows safe tool state + database mutations
```

### Files

- **`scheduler.py`** — `Scheduler` class managing lane queues, session locks, and job dispatch
- **`lanes.py`** — `Lane` class: priority-ordered queue with `enqueue()`, `dequeue()`, `process()`

### Key Classes

```python
class Scheduler:
    """Manages 4 priority lanes + per-session asyncio.Lock."""
    async def schedule(
        self,
        coro: Coroutine,
        lane: Lane,
        session_id: str | None = None,
        priority: int = 0
    ) -> T:
        """Enqueue coro to lane with optional session lock."""

class Lane:
    """Priority-ordered queue for a lane."""
    async def enqueue(self, item: T, priority: int = 0) -> None:
        """Insert into priority queue."""
    async def dequeue(self) -> T:
        """Pop next item (highest priority first)."""
    async def process(self, handler: Callable) -> None:
        """Worker loop: dequeue + run handler."""
```

### Usage

```python
from pyclaw.scheduler import get_scheduler, Lane

scheduler = get_scheduler()

# High-priority user request
await scheduler.schedule(
    agent_loop_coro,
    lane=Lane.MAIN,
    session_id=session_id,
    priority=10
)

# Background cron job
await scheduler.schedule(
    cron_job_coro,
    lane=Lane.CRON,
    priority=0
)
```

## Cron Service (`pyclaw/cron/`)

Background job runner scanning `cron_jobs` PostgreSQL table. Uses `croniter` to calculate next run times. Fires jobs via the agent loop, logs results to `cron_run_logs`.

### Schema

```sql
-- cron_jobs: Defines recurring jobs
CREATE TABLE cron_jobs (
    id BIGINT PRIMARY KEY,
    team_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    agent_id BIGINT NOT NULL,
    cron_expr TEXT NOT NULL,         -- "0 9 * * 1" (9am Monday)
    name TEXT,
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- cron_run_logs: Records of job executions
CREATE TABLE cron_run_logs (
    id BIGINT PRIMARY KEY,
    job_id BIGINT NOT NULL REFERENCES cron_jobs(id),
    run_start TIMESTAMP,
    run_end TIMESTAMP,
    status TEXT,                      -- "success", "failed", "timeout"
    output TEXT,                      -- Result or error message
    error_trace TEXT
);
```

### Files

- **`service.py`** — `CronService` class: scan loop, job scheduling, logging
- **`__init__.py`** — Exports `init_cron_service()`, `make_default_job_handler()`

### Key Classes

```python
class CronService:
    """Background cron job runner."""

    async def start(self) -> None:
        """Start background scan loop."""

    async def stop(self) -> None:
        """Stop scan loop gracefully."""

    async def _scan_loop(self) -> None:
        """Poll cron_jobs every 10s, fire due jobs."""

    async def _fire_job(
        self,
        job: CronJob,
        handler: Callable[[CronJob], Coroutine]
    ) -> None:
        """Execute job, log result to cron_run_logs."""

# Default job handler (runs agent for each cron job)
async def make_default_job_handler(pool, encryption_key):
    """Loads agent context, runs agent loop."""
    async def handler(job: CronJob) -> None:
        agent = await load_agent(pool, job.agent_id)
        result = await agent_loop(agent, "Run scheduled job", pool, encryption_key)
        # Logs automatically via CronService
    return handler
```

### Usage in `main.py`

```python
from pyclaw.cron.service import init_cron_service, make_default_job_handler

@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = await db.init()

    # Create cron service
    handler = make_default_job_handler(pool, cfg.encryption_key)
    cron_svc = init_cron_service(pool, handler)
    cron_svc.start()  # Background loop starts

    yield

    await cron_svc.stop()  # Graceful shutdown
```

## Channel Manager (`pyclaw/channels/`)

Unified bot framework supporting 7 messaging platforms. Handles lifecycle (start/stop), message dispatch, and format conversion.

### Architecture

```
Channel ABC (base class)
├── protocol: message enums + Channel interface
├── Telegram (long-polling)
├── Discord (slash commands + reactions)
├── Slack (Web API + webhooks)
├── Feishu/Lark (card messages + refresh)
├── WhatsApp (Cloud API)
├── Zalo OA (Official Account)
└── Zalo Personal (WebSocket bridge)

Manager orchestrates lifecycle + dispatch
Format converters: Markdown → platform-native
```

### Files

- **`protocol.py`** — `Channel` ABC, `MessageType` enum, `Message` schema
- **`manager.py`** — `ChannelManager` class: lifecycle, dispatch, registration
- **`format.py`** — Format converters (telegram_html, slack_mrkdwn, etc.)
- **`telegram.py`**, **`discord.py`**, **`slack.py`**, **`feishu.py`**, **`whatsapp.py`**, **`zalo_oa.py`**, **`zalo_personal.py`** — Platform implementations

### Key Classes

```python
class Channel(ABC):
    """Base channel interface."""

    async def start(self) -> None:
        """Start listener/poller."""

    async def stop(self) -> None:
        """Stop gracefully."""

    async def send(
        self,
        chat_id: str,
        message: str,
        format: str = "markdown"  # "telegram_html", "slack_mrkdwn", etc.
    ) -> None:
        """Send message to chat."""

    async def on_message(self, msg: Message) -> None:
        """Handle incoming message (call from listener)."""

class ChannelManager:
    """Manages all channels."""

    async def start_all(self) -> None:
        """Start all registered channels."""

    async def stop_all(self) -> None:
        """Stop all channels gracefully."""

    async def dispatch(
        self,
        channel_name: str,
        chat_id: str,
        message: str
    ) -> None:
        """Route message to channel."""

    def register(self, name: str, channel: Channel) -> None:
        """Register a channel instance."""

def init_channel_manager() -> ChannelManager:
    """Factory: creates manager + loads channels from env/config."""
```

### Format Converters

```python
def telegram_html(markdown: str) -> str:
    """Markdown → Telegram HTML.
    **bold** → <b>bold</b>
    *italic* → <i>italic</i>
    `code` → <code>code</code>
    ``` → <pre>
    """

def slack_mrkdwn(markdown: str) -> str:
    """Markdown → Slack mrkdwn.
    **bold** → *bold*
    *italic* → _italic_
    `code` → `code`
    ``` → ```
    """

def discord_markdown(markdown: str) -> str:
    """Markdown → Discord markdown (smart code blocks)."""

def feishu_richtext(markdown: str) -> dict:
    """Markdown → Feishu rich text JSON.
    Supports links, @mentions, colors.
    """

def chunk_text(text: str, platform: str, max_length: int = None) -> list[str]:
    """Split text by platform message limit.
    Telegram: 4096 chars, Discord: 2000 chars, etc.
    """
```

### Platform Implementations

#### Telegram (`telegram.py`)

```python
class TelegramChannel(Channel):
    """Telegram Bot API via long-polling."""

    def __init__(self, token: str):
        self.token = token
        self.api_base = "https://api.telegram.org/bot{token}"
        self.running = False

    async def start(self) -> None:
        """Start polling getUpdates()."""

    async def send(self, chat_id: str, message: str, format: str = "telegram_html") -> None:
        """POST sendMessage to Telegram API."""
```

#### Discord (`discord.py`)

```python
class DiscordChannel(Channel):
    """Discord Bot API via slash commands + webhooks."""

    def __init__(self, token: str, app_id: str):
        self.token = token
        self.app_id = app_id

    async def start(self) -> None:
        """Register slash commands, start webhook listener."""

    async def send(self, channel_id: str, message: str, format: str = "discord_markdown") -> None:
        """POST message to Discord channel."""
```

#### Slack (`slack.py`)

```python
class SlackChannel(Channel):
    """Slack Web API + incoming webhooks."""

    def __init__(self, bot_token: str, signing_secret: str):
        self.bot_token = bot_token
        self.signing_secret = signing_secret

    async def send(self, channel_id: str, message: str) -> None:
        """POST chat.postMessage to Slack Web API."""
```

#### Feishu/Lark (`feishu.py`)

```python
class FeishuChannel(Channel):
    """Feishu/Lark API with card messages + token refresh."""

    def __init__(self, app_id: str, app_secret: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self.access_token = None
        self.token_expiry = None

    async def _refresh_token(self) -> None:
        """Get new tenant access token."""

    async def send(self, chat_id: str, message: str) -> None:
        """POST card message to Feishu."""
```

#### WhatsApp (`whatsapp.py`)

```python
class WhatsAppChannel(Channel):
    """WhatsApp Cloud API (webhook-based)."""

    def __init__(self, phone_number_id: str, access_token: str):
        self.phone_number_id = phone_number_id
        self.access_token = access_token

    async def send(self, phone: str, message: str) -> None:
        """POST message to WhatsApp Cloud API."""
```

#### Zalo OA (`zalo_oa.py`)

```python
class ZaloOAChannel(Channel):
    """Zalo Official Account API."""

    def __init__(self, oa_id: str, access_token: str):
        self.oa_id = oa_id
        self.access_token = access_token

    async def send(self, user_id: str, message: str) -> None:
        """POST message to Zalo API."""
```

#### Zalo Personal (`zalo_personal.py`)

```python
class ZaloPersonalChannel(Channel):
    """Zalo Personal WS bridge."""

    def __init__(self, ws_url: str):
        self.ws_url = ws_url
        self.ws = None

    async def start(self) -> None:
        """Connect to WS bridge."""

    async def send(self, user_id: str, message: str) -> None:
        """Send via WS."""
```

### Usage in `main.py`

```python
from pyclaw.channels.manager import init_channel_manager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ... db, scheduler ...

    # Initialize channels
    channel_mgr = init_channel_manager()
    await channel_mgr.start_all()

    yield

    await channel_mgr.stop_all()
    # ... cleanup ...
```

## Database Tables

Wave 4 assumes the following tables exist in PostgreSQL (managed by Go gateway migrations):

```sql
-- cron_jobs: Recurring job definitions
CREATE TABLE cron_jobs (
    id BIGINT PRIMARY KEY,
    team_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    agent_id BIGINT NOT NULL,
    cron_expr TEXT NOT NULL,
    name TEXT,
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- cron_run_logs: Job execution records
CREATE TABLE cron_run_logs (
    id BIGINT PRIMARY KEY,
    job_id BIGINT NOT NULL,
    run_start TIMESTAMP,
    run_end TIMESTAMP,
    status TEXT,
    output TEXT,
    error_trace TEXT
);

-- llm_providers: LLM config (used by agent loop)
CREATE TABLE llm_providers (
    id BIGINT PRIMARY KEY,
    team_id BIGINT NOT NULL,
    provider TEXT,              -- "openai", "anthropic", "dashscope", etc.
    api_key_encrypted TEXT,     -- Encrypted with GOCLAW_ENCRYPTION_KEY
    config_json TEXT,
    created_at TIMESTAMP
);
```

## Testing

Wave 4 includes `tests/test_wave4.py` with 34 tests:

```bash
pytest tests/test_wave4.py -v

# Test scheduler lanes
pytest tests/test_wave4.py::test_scheduler_lane_priority -v

# Test cron service
pytest tests/test_wave4.py::test_cron_scan_due_jobs -v

# Test channel manager
pytest tests/test_wave4.py::test_channel_manager_dispatch -v

# Test format converters
pytest tests/test_wave4.py::test_telegram_html_format -v
```

## Environment Variables (Wave 4)

| Variable | Purpose | Example |
|----------|---------|---------|
| `GOCLAW_TELEGRAM_TOKEN` | Telegram bot token | `123:ABC...` |
| `GOCLAW_DISCORD_TOKEN` | Discord bot token | `MTk...` |
| `GOCLAW_DISCORD_APP_ID` | Discord app ID | `123456789` |
| `GOCLAW_SLACK_BOT_TOKEN` | Slack bot token | `xoxb-...` |
| `GOCLAW_SLACK_SIGNING_SECRET` | Slack signing secret | `abc123...` |
| `GOCLAW_FEISHU_APP_ID` | Feishu app ID | `cli_...` |
| `GOCLAW_FEISHU_APP_SECRET` | Feishu app secret | `...` |
| `GOCLAW_WHATSAPP_PHONE_ID` | WhatsApp phone number ID | `123456789` |
| `GOCLAW_WHATSAPP_ACCESS_TOKEN` | WhatsApp access token | `AAAA...` |
| `GOCLAW_ZALO_OA_ID` | Zalo OA ID | `...` |
| `GOCLAW_ZALO_OA_TOKEN` | Zalo OA access token | `...` |
| `GOCLAW_ZALO_PERSONAL_WS_URL` | Zalo Personal bridge WS URL | `ws://localhost:9000` |

Load from `.env` or pass via environment. See `pyclaw/config.py` for parsing.

## Concurrency & Safety

### Per-Session Serial Execution

```python
# Session A: user sends message → acquired lock
# Session A: agent loops (LLM call, tool execution, DB update)
# Session A: lock released

# Session B: concurrent request allowed (different session)
# Session C: concurrent request allowed (different session)

# Session A: user sends another message → waits for lock
```

### Lane Priority

```
Lane.MAIN:      User requests (interactive, priority 10)
Lane.SUBAGENT:  Nested agents (priority 5)
Lane.TEAM:      Team ops (priority 3)
Lane.CRON:      Background jobs (priority 1)

Scheduler processes MAIN before SUBAGENT before TEAM before CRON.
Within a lane, higher numeric priority dequeues first.
```

## Future Enhancements

- **Message callbacks** — Handle reactions, replies, button clicks
- **Channel persistence** — Save channel state across restarts
- **Webhook signing** — Verify incoming messages (Slack, Discord, WhatsApp)
- **Rate limiting** — Per-channel per-user throttling
- **Batch channels** — Group chat forwarding (multi-channel broadcast)
- **Agent-channel binding** — Route agent responses to specific channels

## References

- Scheduler: `/pyclaw/scheduler/scheduler.py`, `/pyclaw/scheduler/lanes.py`
- Cron: `/pyclaw/cron/service.py`
- Channels: `/pyclaw/channels/` (all implementations)
- Main: `/pyclaw/main.py` (lifespan integration)
- Tests: `/tests/test_wave4.py`

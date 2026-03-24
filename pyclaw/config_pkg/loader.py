"""Config loader — reads config.json (JSON5) + env var overlays.

Mirrors Go internal/config/config_load.go.
Secrets come from env vars only, never from config file.
"""
from __future__ import annotations

import json
import os
from typing import Optional

try:
    import json5 as _json5_mod
    _load_json = _json5_mod.loads
except ImportError:
    _load_json = json.loads   # fallback for plain JSON configs

from pyclaw.config_pkg.models import (
    Settings, DatabaseConfig, GatewayConfig, AgentDefaults, AgentsConfig,
    AgentSpec, ChannelsConfig, ProvidersConfig, ProviderConfig, OllamaConfig,
    ClaudeCLIConfig, ACPConfig, ToolsConfig, WebToolsConfig, DuckDuckGoConfig,
    BrowserToolConfig, ExecApprovalConfig, TtsConfig, CronConfig, SessionsConfig,
    SkillsConfig, TelegramConfig, DiscordConfig, SlackConfig, FeishuConfig,
    ZaloConfig, ZaloPersonalConfig, WhatsAppConfig, SubagentsConfig,
)

_settings: Optional[Settings] = None


def _ev(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def _evi(key: str, default: int = 0) -> int:
    v = os.environ.get(key, "")
    try:
        return int(v) if v else default
    except ValueError:
        return default


def _load_provider(d: dict) -> ProviderConfig:
    return ProviderConfig(
        api_key=d.get("api_key", ""),
        api_base=d.get("api_base", ""),
    )


def load() -> Settings:
    """Load settings from config file + env vars. Cached after first call."""
    global _settings
    if _settings is not None:
        return _settings

    cfg: dict = {}
    config_path = _ev("GOCLAW_CONFIG")
    if config_path and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = _load_json(f.read()) or {}

    s = Settings()

    # ── data_dir ─────────────────────────────────────────────────────────────
    s.data_dir = cfg.get("data_dir", "~/.goclaw/data")

    # ── secrets from env only ─────────────────────────────────────────────────
    s.encryption_key = _ev("GOCLAW_ENCRYPTION_KEY")
    s.database.postgres_dsn = _ev("GOCLAW_POSTGRES_DSN")
    s.database.redis_dsn = _ev("GOCLAW_REDIS_DSN")

    # ── gateway ───────────────────────────────────────────────────────────────
    gw = cfg.get("gateway", {})
    s.gateway.host = _ev("GOCLAW_HOST") or gw.get("host", "0.0.0.0")
    s.gateway.port = _evi("GOCLAW_PYTHON_PORT") or gw.get("python_port", 18791)
    s.gateway.token = _ev("GOCLAW_GATEWAY_TOKEN")
    s.gateway.max_message_chars = gw.get("max_message_chars", 0)
    s.gateway.rate_limit_rpm = gw.get("rate_limit_rpm", 20)
    s.gateway.block_reply = bool(gw.get("block_reply", False))

    # ── agents ────────────────────────────────────────────────────────────────
    ags = cfg.get("agents", {})
    ad = ags.get("defaults", {})
    d = s.agents.defaults
    d.workspace = ad.get("workspace", "~/.goclaw/workspace")
    d.restrict_to_workspace = bool(ad.get("restrict_to_workspace", True))
    d.provider = ad.get("provider", "")
    d.model = ad.get("model", "")
    d.max_tokens = int(ad.get("max_tokens", 4096))
    d.temperature = float(ad.get("temperature", 0.7))
    d.max_tool_iterations = int(ad.get("max_tool_iterations", 20))
    d.context_window = int(ad.get("context_window", 200000))
    d.max_tool_calls = int(ad.get("max_tool_calls", 25))
    d.agent_type = ad.get("agent_type", "open")
    sub = ad.get("subagents", {})
    d.subagents.max_concurrent = int(sub.get("max_concurrent", 20))
    d.subagents.max_spawn_depth = int(sub.get("max_spawn_depth", 1))

    # per-agent list
    for agent_id, agent_cfg in ags.get("list", {}).items():
        s.agents.list[agent_id] = AgentSpec(
            provider=agent_cfg.get("provider", ""),
            model=agent_cfg.get("model", ""),
            max_tokens=int(agent_cfg.get("max_tokens", 0)),
            temperature=float(agent_cfg.get("temperature", 0.0)),
            workspace=agent_cfg.get("workspace", ""),
            agent_type=agent_cfg.get("agent_type", ""),
            extra=agent_cfg,
        )

    # ── providers ─────────────────────────────────────────────────────────────
    prov = cfg.get("providers", {})
    s.providers.anthropic = _load_provider(prov.get("anthropic", {}))
    s.providers.openai = _load_provider(prov.get("openai", {}))
    s.providers.openrouter = _load_provider(prov.get("openrouter", {}))
    s.providers.groq = _load_provider(prov.get("groq", {}))
    s.providers.gemini = _load_provider(prov.get("gemini", {}))
    s.providers.deepseek = _load_provider(prov.get("deepseek", {}))
    s.providers.mistral = _load_provider(prov.get("mistral", {}))
    s.providers.xai = _load_provider(prov.get("xai", {}))
    s.providers.minimax = _load_provider(prov.get("minimax", {}))
    s.providers.cohere = _load_provider(prov.get("cohere", {}))
    s.providers.perplexity = _load_provider(prov.get("perplexity", {}))
    s.providers.dashscope = _load_provider(prov.get("dashscope", {}))
    s.providers.bailian = _load_provider(prov.get("bailian", {}))
    s.providers.zai = _load_provider(prov.get("zai", {}))
    s.providers.zai_coding = _load_provider(prov.get("zai_coding", {}))
    s.providers.ollama_cloud = _load_provider(prov.get("ollama_cloud", {}))
    ollama_h = prov.get("ollama", {})
    s.providers.ollama.host = ollama_h.get("host", "")
    cli_c = prov.get("claude_cli", {})
    s.providers.claude_cli.cli_path = cli_c.get("cli_path", "claude")
    s.providers.claude_cli.model = cli_c.get("model", "sonnet")
    s.providers.claude_cli.base_work_dir = cli_c.get("base_work_dir", "")
    s.providers.claude_cli.perm_mode = cli_c.get("perm_mode", "bypassPermissions")
    acp_c = prov.get("acp", {})
    s.providers.acp.binary = acp_c.get("binary", "")
    s.providers.acp.args = acp_c.get("args", [])
    s.providers.acp.model = acp_c.get("model", "")
    s.providers.acp.work_dir = acp_c.get("work_dir", "")
    s.providers.acp.idle_ttl = acp_c.get("idle_ttl", "5m")
    s.providers.acp.perm_mode = acp_c.get("perm_mode", "approve-all")
    # env overlay for provider API keys
    _apply_env_providers(s.providers)

    # ── channels ─────────────────────────────────────────────────────────────
    ch = cfg.get("channels", {})
    _load_telegram(s.channels, ch.get("telegram", {}))
    _load_discord(s.channels, ch.get("discord", {}))
    _load_slack(s.channels, ch.get("slack", {}))
    _load_feishu(s.channels, ch.get("feishu", {}))
    _load_zalo(s.channels, ch.get("zalo", {}))
    _load_zalo_personal(s.channels, ch.get("zalo_personal", {}))
    _load_whatsapp(s.channels, ch.get("whatsapp", {}))
    # env overlay for channel secrets
    _apply_env_channels(s.channels)

    # ── tools ─────────────────────────────────────────────────────────────────
    tools = cfg.get("tools", {})
    web = tools.get("web", {})
    ddg = web.get("duckduckgo", {})
    s.tools.web.duckduckgo.enabled = bool(ddg.get("enabled", True))
    s.tools.web.duckduckgo.max_results = int(ddg.get("max_results", 5))
    browser = tools.get("browser", {})
    s.tools.browser.enabled = bool(browser.get("enabled", True))
    s.tools.browser.headless = bool(browser.get("headless", True))
    s.tools.browser.executable_path = browser.get("executable_path", "")
    exec_a = tools.get("exec_approval", {})
    s.tools.exec_approval.security = exec_a.get("security", "full")
    s.tools.exec_approval.ask = exec_a.get("ask", "off")
    s.tools.rate_limit_per_hour = int(tools.get("rate_limit_per_hour", 150))

    # ── tts ───────────────────────────────────────────────────────────────────
    tts = cfg.get("tts", {})
    s.tts.provider = tts.get("provider", "")
    s.tts.voice = tts.get("voice", "")
    s.tts.model = tts.get("model", "")
    s.tts.api_base = tts.get("api_base", "")
    s.tts.api_key = _ev("GOCLAW_TTS_API_KEY")

    # ── cron ──────────────────────────────────────────────────────────────────
    cron = cfg.get("cron", {})
    s.cron.max_retries = int(cron.get("max_retries", 3))
    s.cron.retry_base_delay = cron.get("retry_base_delay", "2s")
    s.cron.retry_max_delay = cron.get("retry_max_delay", "30s")

    # ── sessions ──────────────────────────────────────────────────────────────
    sess = cfg.get("sessions", {})
    s.sessions.max_per_user = int(sess.get("max_per_user", 50))
    s.sessions.idle_ttl = sess.get("idle_ttl", "24h")

    # ── skills ────────────────────────────────────────────────────────────────
    skills = cfg.get("skills", {})
    s.skills.storage_dir = skills.get("storage_dir", "")

    _settings = s
    return s


def _apply_env_providers(p: "ProvidersConfig") -> None:
    """Overlay provider API keys from environment variables."""
    _env_key = [
        ("GOCLAW_ANTHROPIC_API_KEY", p.anthropic),
        ("GOCLAW_OPENAI_API_KEY", p.openai),
        ("GOCLAW_OPENROUTER_API_KEY", p.openrouter),
        ("GOCLAW_GROQ_API_KEY", p.groq),
        ("GOCLAW_GEMINI_API_KEY", p.gemini),
        ("GOCLAW_DEEPSEEK_API_KEY", p.deepseek),
        ("GOCLAW_MISTRAL_API_KEY", p.mistral),
        ("GOCLAW_XAI_API_KEY", p.xai),
        ("GOCLAW_MINIMAX_API_KEY", p.minimax),
        ("GOCLAW_COHERE_API_KEY", p.cohere),
        ("GOCLAW_PERPLEXITY_API_KEY", p.perplexity),
        ("GOCLAW_DASHSCOPE_API_KEY", p.dashscope),
        ("GOCLAW_BAILIAN_API_KEY", p.bailian),
        ("GOCLAW_ZAI_API_KEY", p.zai),
        ("GOCLAW_ZAI_CODING_API_KEY", p.zai_coding),
        ("GOCLAW_OLLAMA_CLOUD_API_KEY", p.ollama_cloud),
    ]
    for env_name, pc in _env_key:
        val = _ev(env_name)
        if val:
            pc.api_key = val
    if _ev("GOCLAW_OLLAMA_HOST"):
        p.ollama.host = _ev("GOCLAW_OLLAMA_HOST")


def _load_telegram(channels: "ChannelsConfig", d: dict) -> None:
    t = channels.telegram
    t.enabled = bool(d.get("enabled", False))
    t.token = d.get("token", "")
    t.proxy = d.get("proxy", "")
    t.api_server = d.get("api_server", "")
    t.allow_from = d.get("allow_from", [])
    t.dm_policy = d.get("dm_policy", "pairing")
    t.group_policy = d.get("group_policy", "open")
    t.require_mention = d.get("require_mention")
    t.history_limit = int(d.get("history_limit", 50))
    t.dm_stream = d.get("dm_stream")
    t.group_stream = d.get("group_stream")
    t.reaction_level = d.get("reaction_level", "full")
    t.media_max_bytes = int(d.get("media_max_bytes", 20 * 1024 * 1024))
    t.stt_proxy_url = d.get("stt_proxy_url", "")
    t.stt_api_key = d.get("stt_api_key", "")
    t.voice_agent_id = d.get("voice_agent_id", "")


def _load_discord(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.discord
    c.enabled = bool(d.get("enabled", False))
    c.token = d.get("token", "")
    c.allow_from = d.get("allow_from", [])
    c.dm_policy = d.get("dm_policy", "open")
    c.group_policy = d.get("group_policy", "open")
    c.require_mention = d.get("require_mention")


def _load_slack(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.slack
    c.enabled = bool(d.get("enabled", False))
    c.bot_token = d.get("bot_token", "")
    c.app_token = d.get("app_token", "")
    c.signing_secret = d.get("signing_secret", "")
    c.allow_from = d.get("allow_from", [])
    c.dm_policy = d.get("dm_policy", "open")
    c.channel_policy = d.get("channel_policy", "open")


def _load_feishu(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.feishu
    c.enabled = bool(d.get("enabled", False))
    c.app_id = d.get("app_id", "")
    c.app_secret = d.get("app_secret", "")
    c.verification_token = d.get("verification_token", "")
    c.encrypt_key = d.get("encrypt_key", "")
    c.allow_from = d.get("allow_from", [])
    c.dm_policy = d.get("dm_policy", "open")
    c.group_policy = d.get("group_policy", "open")
    c.require_mention = d.get("require_mention")


def _load_zalo(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.zalo
    c.enabled = bool(d.get("enabled", False))
    c.oa_id = d.get("oa_id", "")
    c.token = d.get("token", "")
    c.app_secret = d.get("app_secret", "")
    c.webhook_secret = d.get("webhook_secret", "")
    c.allow_from = d.get("allow_from", [])


def _load_zalo_personal(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.zalo_personal
    c.enabled = bool(d.get("enabled", False))
    c.cookie = d.get("cookie", "")
    c.imei = d.get("imei", "")
    c.allow_from = d.get("allow_from", [])


def _load_whatsapp(channels: "ChannelsConfig", d: dict) -> None:
    c = channels.whatsapp
    c.enabled = bool(d.get("enabled", False))
    c.phone_number_id = d.get("phone_number_id", "")
    c.access_token = d.get("access_token", "")
    c.webhook_secret = d.get("webhook_secret", "")


def _apply_env_channels(ch: "ChannelsConfig") -> None:
    """Overlay channel secrets from environment variables."""
    if v := _ev("GOCLAW_TELEGRAM_TOKEN"):
        ch.telegram.token = v
    if v := _ev("GOCLAW_DISCORD_TOKEN"):
        ch.discord.token = v
    if v := _ev("GOCLAW_SLACK_BOT_TOKEN"):
        ch.slack.bot_token = v
    if v := _ev("GOCLAW_SLACK_APP_TOKEN"):
        ch.slack.app_token = v
    if v := _ev("GOCLAW_SLACK_SIGNING_SECRET"):
        ch.slack.signing_secret = v
    if v := _ev("GOCLAW_FEISHU_APP_ID"):
        ch.feishu.app_id = v
    if v := _ev("GOCLAW_FEISHU_APP_SECRET"):
        ch.feishu.app_secret = v
    if v := _ev("GOCLAW_FEISHU_ENCRYPT_KEY"):
        ch.feishu.encrypt_key = v
    if v := _ev("GOCLAW_ZALO_TOKEN"):
        ch.zalo.token = v
    if v := _ev("GOCLAW_ZALO_WEBHOOK_SECRET"):
        ch.zalo.webhook_secret = v


def get() -> Settings:
    """Return cached settings (loads on first call)."""
    return load()


def reset() -> None:
    """Reset cached settings (for testing / hot-reload)."""
    global _settings
    _settings = None

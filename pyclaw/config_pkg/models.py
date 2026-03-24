"""Config dataclasses — mirrors Go internal/config/config.go + config_channels.go."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


# ── Primitives ────────────────────────────────────────────────────────────────

@dataclass
class DatabaseConfig:
    postgres_dsn: str = ""   # from env GOCLAW_POSTGRES_DSN only
    redis_dsn: str = ""      # from env GOCLAW_REDIS_DSN only


@dataclass
class GatewayConfig:
    host: str = "0.0.0.0"
    port: int = 18791            # Python runs on 18791, Go on 18790
    token: str = ""              # from env GOCLAW_GATEWAY_TOKEN only
    max_message_chars: int = 0
    rate_limit_rpm: int = 20
    block_reply: bool = False


@dataclass
class SubagentsConfig:
    max_concurrent: int = 20
    max_spawn_depth: int = 1


@dataclass
class CompactionConfig:
    reserve_tokens_floor: int = 20000
    max_history_share: float = 0.75
    min_messages: int = 200
    keep_last_messages: int = 4


@dataclass
class MemoryConfig:
    enabled: Optional[bool] = None   # None = enabled (Go: *bool default true)
    embedding_provider: str = ""
    embedding_model: str = "text-embedding-3-small"
    max_results: int = 6


@dataclass
class SandboxConfig:
    mode: str = "off"   # "off", "non-main", "all"
    image: str = "goclaw-sandbox:bookworm-slim"
    workspace_access: str = "rw"
    memory_mb: int = 512


@dataclass
class AgentDefaults:
    workspace: str = "~/.goclaw/workspace"
    restrict_to_workspace: bool = True
    provider: str = ""
    model: str = ""
    max_tokens: int = 4096
    temperature: float = 0.7
    max_tool_iterations: int = 20
    context_window: int = 200000
    max_tool_calls: int = 25
    agent_type: str = "open"    # "open" | "predefined"
    subagents: SubagentsConfig = field(default_factory=SubagentsConfig)
    compaction: CompactionConfig = field(default_factory=CompactionConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    sandbox: SandboxConfig = field(default_factory=SandboxConfig)


@dataclass
class AgentSpec:
    """Per-agent overrides (merges with defaults)."""
    provider: str = ""
    model: str = ""
    max_tokens: int = 0
    temperature: float = 0.0
    workspace: str = ""
    agent_type: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class AgentsConfig:
    defaults: AgentDefaults = field(default_factory=AgentDefaults)
    list: dict[str, AgentSpec] = field(default_factory=dict)


# ── Provider configs ──────────────────────────────────────────────────────────

@dataclass
class ProviderConfig:
    api_key: str = ""
    api_base: str = ""


@dataclass
class OllamaConfig:
    host: str = ""   # e.g. "http://localhost:11434"


@dataclass
class ClaudeCLIConfig:
    cli_path: str = "claude"
    model: str = "sonnet"
    base_work_dir: str = ""
    perm_mode: str = "bypassPermissions"


@dataclass
class ACPConfig:
    binary: str = ""
    args: list[str] = field(default_factory=list)
    model: str = ""
    work_dir: str = ""
    idle_ttl: str = "5m"
    perm_mode: str = "approve-all"


@dataclass
class ProvidersConfig:
    anthropic: ProviderConfig = field(default_factory=ProviderConfig)
    openai: ProviderConfig = field(default_factory=ProviderConfig)
    openrouter: ProviderConfig = field(default_factory=ProviderConfig)
    groq: ProviderConfig = field(default_factory=ProviderConfig)
    gemini: ProviderConfig = field(default_factory=ProviderConfig)
    deepseek: ProviderConfig = field(default_factory=ProviderConfig)
    mistral: ProviderConfig = field(default_factory=ProviderConfig)
    xai: ProviderConfig = field(default_factory=ProviderConfig)
    minimax: ProviderConfig = field(default_factory=ProviderConfig)
    cohere: ProviderConfig = field(default_factory=ProviderConfig)
    perplexity: ProviderConfig = field(default_factory=ProviderConfig)
    dashscope: ProviderConfig = field(default_factory=ProviderConfig)
    bailian: ProviderConfig = field(default_factory=ProviderConfig)
    zai: ProviderConfig = field(default_factory=ProviderConfig)
    zai_coding: ProviderConfig = field(default_factory=ProviderConfig)
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    ollama_cloud: ProviderConfig = field(default_factory=ProviderConfig)
    claude_cli: ClaudeCLIConfig = field(default_factory=ClaudeCLIConfig)
    acp: ACPConfig = field(default_factory=ACPConfig)

    def api_base_for_type(self, provider_type: str) -> str:
        """Return config-level api_base for a given provider type."""
        _map = {
            "anthropic_native": self.anthropic.api_base,
            "openai": self.openai.api_base,
            "openai_compat": self.openai.api_base,
            "openrouter": self.openrouter.api_base,
            "groq": self.groq.api_base,
            "deepseek": self.deepseek.api_base,
            "gemini_native": self.gemini.api_base,
            "mistral": self.mistral.api_base,
            "xai": self.xai.api_base,
            "minimax_native": self.minimax.api_base,
            "cohere": self.cohere.api_base,
            "perplexity": self.perplexity.api_base,
            "dashscope": self.dashscope.api_base,
            "bailian": self.bailian.api_base,
            "zai": self.zai.api_base,
            "zai_coding": self.zai_coding.api_base,
            "ollama_cloud": self.ollama_cloud.api_base,
        }
        return _map.get(provider_type, "")

    def has_any_provider(self) -> bool:
        return any([
            self.anthropic.api_key, self.openai.api_key, self.openrouter.api_key,
            self.groq.api_key, self.gemini.api_key, self.deepseek.api_key,
            self.mistral.api_key, self.xai.api_key, self.minimax.api_key,
            self.cohere.api_key, self.perplexity.api_key, self.dashscope.api_key,
            self.bailian.api_key, self.zai.api_key, self.zai_coding.api_key,
            self.ollama.host, self.ollama_cloud.api_key,
            self.claude_cli.cli_path, self.acp.binary,
        ])


# ── Channel configs ───────────────────────────────────────────────────────────

@dataclass
class TelegramGroupConfig:
    group_policy: str = ""
    require_mention: Optional[bool] = None
    allow_from: list[str] = field(default_factory=list)
    enabled: Optional[bool] = None
    skills: Optional[list[str]] = None
    tools: Optional[list[str]] = None
    system_prompt: str = ""


@dataclass
class TelegramConfig:
    enabled: bool = False
    token: str = ""
    proxy: str = ""
    api_server: str = ""
    allow_from: list[str] = field(default_factory=list)
    dm_policy: str = "pairing"      # "pairing" | "allowlist" | "open" | "disabled"
    group_policy: str = "open"
    require_mention: Optional[bool] = None
    history_limit: int = 50
    dm_stream: Optional[bool] = None
    group_stream: Optional[bool] = None
    reaction_level: str = "full"    # "off" | "minimal" | "full"
    media_max_bytes: int = 20 * 1024 * 1024
    stt_proxy_url: str = ""
    stt_api_key: str = ""
    voice_agent_id: str = ""
    groups: dict[str, TelegramGroupConfig] = field(default_factory=dict)


@dataclass
class DiscordConfig:
    enabled: bool = False
    token: str = ""
    allow_from: list[str] = field(default_factory=list)
    dm_policy: str = "open"
    group_policy: str = "open"
    require_mention: Optional[bool] = None


@dataclass
class SlackConfig:
    enabled: bool = False
    bot_token: str = ""
    app_token: str = ""
    signing_secret: str = ""
    allow_from: list[str] = field(default_factory=list)
    dm_policy: str = "open"
    channel_policy: str = "open"


@dataclass
class FeishuConfig:
    enabled: bool = False
    app_id: str = ""
    app_secret: str = ""
    verification_token: str = ""
    encrypt_key: str = ""
    allow_from: list[str] = field(default_factory=list)
    dm_policy: str = "open"
    group_policy: str = "open"
    require_mention: Optional[bool] = None


@dataclass
class ZaloConfig:
    enabled: bool = False
    oa_id: str = ""
    token: str = ""
    app_secret: str = ""
    webhook_secret: str = ""
    allow_from: list[str] = field(default_factory=list)


@dataclass
class ZaloPersonalConfig:
    enabled: bool = False
    cookie: str = ""
    imei: str = ""
    allow_from: list[str] = field(default_factory=list)


@dataclass
class WhatsAppConfig:
    enabled: bool = False
    phone_number_id: str = ""
    access_token: str = ""
    webhook_secret: str = ""


@dataclass
class PendingCompactionConfig:
    threshold: int = 50
    keep_recent: int = 15
    max_tokens: int = 4096
    provider: str = ""
    model: str = ""


@dataclass
class ChannelsConfig:
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    discord: DiscordConfig = field(default_factory=DiscordConfig)
    slack: SlackConfig = field(default_factory=SlackConfig)
    feishu: FeishuConfig = field(default_factory=FeishuConfig)
    zalo: ZaloConfig = field(default_factory=ZaloConfig)
    zalo_personal: ZaloPersonalConfig = field(default_factory=ZaloPersonalConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    pending_compaction: Optional[PendingCompactionConfig] = None


# ── Tools configs ─────────────────────────────────────────────────────────────

@dataclass
class DuckDuckGoConfig:
    enabled: bool = True
    max_results: int = 5


@dataclass
class WebToolsConfig:
    duckduckgo: DuckDuckGoConfig = field(default_factory=DuckDuckGoConfig)


@dataclass
class BrowserToolConfig:
    enabled: bool = True
    headless: bool = True
    executable_path: str = ""


@dataclass
class ExecApprovalConfig:
    security: str = "full"   # "full" | "relaxed" | "none"
    ask: str = "off"          # "off" | "on" | "auto"


@dataclass
class ToolsConfig:
    web: WebToolsConfig = field(default_factory=WebToolsConfig)
    browser: BrowserToolConfig = field(default_factory=BrowserToolConfig)
    exec_approval: ExecApprovalConfig = field(default_factory=ExecApprovalConfig)
    rate_limit_per_hour: int = 150


# ── TTS config ────────────────────────────────────────────────────────────────

@dataclass
class TtsConfig:
    provider: str = ""       # "openai", "elevenlabs", "edge", "minimax"
    voice: str = ""
    model: str = ""
    api_key: str = ""        # from env only
    api_base: str = ""


# ── Cron config ───────────────────────────────────────────────────────────────

@dataclass
class CronConfig:
    max_retries: int = 3
    retry_base_delay: str = "2s"
    retry_max_delay: str = "30s"


# ── Sessions config ───────────────────────────────────────────────────────────

@dataclass
class SessionsConfig:
    max_per_user: int = 50
    idle_ttl: str = "24h"


# ── Skills config ─────────────────────────────────────────────────────────────

@dataclass
class SkillsConfig:
    storage_dir: str = ""    # default: dataDir/skills-store/


# ── Root Settings ─────────────────────────────────────────────────────────────

@dataclass
class Settings:
    """Root config — mirrors Go Config struct."""
    data_dir: str = ""
    agents: AgentsConfig = field(default_factory=AgentsConfig)
    channels: ChannelsConfig = field(default_factory=ChannelsConfig)
    providers: ProvidersConfig = field(default_factory=ProvidersConfig)
    gateway: GatewayConfig = field(default_factory=GatewayConfig)
    tools: ToolsConfig = field(default_factory=ToolsConfig)
    sessions: SessionsConfig = field(default_factory=SessionsConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    tts: TtsConfig = field(default_factory=TtsConfig)
    cron: CronConfig = field(default_factory=CronConfig)
    skills: SkillsConfig = field(default_factory=SkillsConfig)
    encryption_key: str = ""   # from env GOCLAW_ENCRYPTION_KEY only

    def has_any_provider(self) -> bool:
        return self.providers.has_any_provider()

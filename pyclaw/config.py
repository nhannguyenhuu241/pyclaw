"""Config loader — backward-compat shim. Delegates to config_pkg.

Secrets come from env vars only, never config.json.
"""
from pyclaw.config_pkg.models import (  # noqa: F401
    Settings, DatabaseConfig, GatewayConfig, AgentDefaults, AgentsConfig,
    ChannelsConfig, ProvidersConfig, ProviderConfig, ToolsConfig,
    TtsConfig, CronConfig, SessionsConfig, SkillsConfig,
    TelegramConfig, DiscordConfig, SlackConfig, FeishuConfig,
    ZaloConfig, ZaloPersonalConfig,
)
from pyclaw.config_pkg.loader import load, get, reset  # noqa: F401
from pyclaw.config_pkg.normalize import normalize_agent_id  # noqa: F401
from pyclaw.config_pkg.tenant_paths import (  # noqa: F401
    tenant_data_dir, tenant_workspace, tenant_team_dir,
    tenant_skills_store_dir, tenant_media_dir,
)
from pyclaw.config_pkg.secrets import masked_copy  # noqa: F401
from pyclaw.config_pkg.hotreload import ConfigWatcher  # noqa: F401

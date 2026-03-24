"""Config default constants — mirrors Go internal/config/defaults.go.

Single source of truth for all agent/gateway default values.
"""

# Agent defaults
DEFAULT_CONTEXT_WINDOW = 200_000
DEFAULT_MAX_TOKENS = 8_192
DEFAULT_MAX_MESSAGE_CHARS = 32_000
DEFAULT_MAX_ITERATIONS = 30
DEFAULT_TEMPERATURE = 0.7
DEFAULT_HISTORY_SHARE = 0.75

# Gateway defaults
DEFAULT_PORT = 18791          # Python port (Go uses 18790)
DEFAULT_RATE_LIMIT_RPM = 20

# Session defaults
DEFAULT_MAX_SESSIONS_PER_USER = 50

# Memory defaults
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_MEMORY_MAX_RESULTS = 6

# Cron defaults
DEFAULT_CRON_MAX_RETRIES = 3

# Tool defaults
DEFAULT_MAX_TOOL_CALLS = 25
DEFAULT_RATE_LIMIT_PER_HOUR = 150

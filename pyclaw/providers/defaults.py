"""Provider defaults — mirrors Go internal/providers/defaults.go."""
DEFAULT_HTTP_TIMEOUT = 300.0  # 5 minutes for streaming responses
SSE_SCAN_BUF_INIT = 64 * 1024     # 64KB initial SSE buffer
SSE_SCAN_BUF_MAX = 1024 * 1024    # 1MB max SSE line
STDIO_SCAN_BUF_INIT = 256 * 1024  # 256KB stdio buffer
STDIO_SCAN_BUF_MAX = 10 * 1024 * 1024  # 10MB max stdio line
__all__ = ["DEFAULT_HTTP_TIMEOUT", "SSE_SCAN_BUF_INIT", "SSE_SCAN_BUF_MAX"]

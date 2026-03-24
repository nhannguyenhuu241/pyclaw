"""WS log tee — forward log messages to WS clients subscribed to logs.

Mirrors Go's internal/gateway/log_tee.go.
Provides a logging handler that appends to the in-memory ring buffer
and optionally fans out to active WS subscribers via event bus.

Security: redacts sensitive field values (keys, tokens, passwords).
"""
from __future__ import annotations

import logging
from typing import Optional

# Keys whose values are redacted before forwarding to WS clients
_SENSITIVE_KEYS = frozenset({"key", "token", "secret", "password", "dsn", "api_key"})

_log_bus: Optional[any] = None


def init_log_tee(bus=None) -> None:
    """Initialize log tee with event bus reference."""
    global _log_bus
    _log_bus = bus


class WSLogHandler(logging.Handler):
    """Python logging handler that feeds log records into the WS log buffer.

    Install via: logging.getLogger().addHandler(WSLogHandler())
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            # Redact sensitive values
            msg = _redact(msg)
            # Append to ring buffer (used by logs.start WS method)
            from pyclaw.ws.methods.logs import append_log
            append_log(msg)
            # Fan out to WS bus if available
            if _log_bus:
                from pyclaw.ws.bus import Event
                _log_bus.publish(Event(
                    name="log.line",
                    payload={"line": msg, "level": record.levelname},
                ))
        except Exception:
            pass


def _redact(text: str) -> str:
    """Redact sensitive key=value pairs from log text."""
    import re
    for key in _SENSITIVE_KEYS:
        # Redact patterns like: key=VALUE, "key": "VALUE", key: VALUE
        text = re.sub(
            rf'(?i)({key})[=:\s]+["\']?[^\s,"\'{{}}]+["\']?',
            rf'\1=***',
            text,
        )
    return text


def install_ws_log_handler(level: int = logging.INFO) -> WSLogHandler:
    """Install the WS log handler on the root logger."""
    handler = WSLogHandler()
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)
    return handler

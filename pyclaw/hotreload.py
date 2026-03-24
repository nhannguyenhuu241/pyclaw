"""Config file watcher — hot-reload on config file changes.

Mirrors Go's internal/config/hotreload.go.
Uses watchfiles (async-native, Rust-backed) or falls back to polling.
Install: pip install watchfiles
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.config.watcher")

_DEBOUNCE = 0.3  # seconds


class ConfigWatcher:
    """Watch a config file for changes and reload on modification."""

    def __init__(self, config_path: str) -> None:
        self._path = Path(config_path)
        self._handlers: list[Callable] = []
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._debounce_handle: Optional[asyncio.TimerHandle] = None

    def on_change(self, handler: Callable[[Any], None]) -> None:
        """Register a callback for config reload. Called with new Config object."""
        self._handlers.append(handler)

    def start(self) -> None:
        if self._running:
            return
        if not self._path.exists():
            logger.warning("config.watcher_path_not_found", path=str(self._path))
            return
        self._running = True
        self._task = asyncio.create_task(self._watch(), name="config-watcher")
        logger.info("config.watcher_started", path=str(self._path))

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _watch(self) -> None:
        try:
            from watchfiles import awatch  # type: ignore
            async for changes in awatch(str(self._path)):
                if not self._running:
                    break
                self._schedule_reload()
        except ImportError:
            # Fallback: poll every 5 seconds
            logger.debug("config.watchfiles_not_installed", hint="pip install watchfiles")
            await self._poll_loop()
        except asyncio.CancelledError:
            pass

    async def _poll_loop(self) -> None:
        import os
        last_mtime = self._path.stat().st_mtime if self._path.exists() else 0.0
        while self._running:
            await asyncio.sleep(5)
            try:
                mtime = self._path.stat().st_mtime
                if mtime != last_mtime:
                    last_mtime = mtime
                    self._schedule_reload()
            except Exception:
                pass

    def _schedule_reload(self) -> None:
        """Schedule reload with debounce."""
        if self._debounce_handle:
            self._debounce_handle.cancel()
        try:
            loop = asyncio.get_running_loop()
            self._debounce_handle = loop.call_later(_DEBOUNCE, self._do_reload)
        except RuntimeError:
            self._do_reload()

    def _do_reload(self) -> None:
        self._debounce_handle = None
        try:
            # Reset cached config and reload
            import pyclaw.config as cfg_module
            cfg_module._settings = None
            cfg = cfg_module.load()
            logger.info("config.reloaded", path=str(self._path))
            for handler in self._handlers:
                try:
                    handler(cfg)
                except Exception as exc:
                    logger.error("config.reload_handler_failed", error=str(exc))
        except Exception as exc:
            logger.error("config.reload_failed", path=str(self._path), error=str(exc))

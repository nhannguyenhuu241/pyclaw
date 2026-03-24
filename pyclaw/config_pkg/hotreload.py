"""Config hot-reload watcher — mirrors Go internal/config/hotreload.go.

Uses asyncio + watchfiles (or polling fallback) to detect config file changes.
Debounces rapid events (300ms). Calls registered handlers with new Settings.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Callable

from pyclaw.config_pkg.models import Settings

logger = logging.getLogger("pyclaw.config.hotreload")

ChangeHandler = Callable[[Settings], None]

_DEBOUNCE_S = 0.3


class ConfigWatcher:
    """Watches a config file for changes and reloads it.

    Usage:
        watcher = ConfigWatcher(config_path)
        watcher.on_change(my_handler)
        await watcher.start()
        ...
        await watcher.stop()
    """

    def __init__(self, config_path: str) -> None:
        self._path = config_path
        self._handlers: list[ChangeHandler] = []
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    def on_change(self, handler: ChangeHandler) -> None:
        """Register a handler to be called when config changes."""
        self._handlers.append(handler)

    async def start(self) -> None:
        """Start watching the config file asynchronously."""
        self._stop_event.clear()
        try:
            import watchfiles  # noqa: F401
            self._task = asyncio.create_task(self._watch_watchfiles())
        except ImportError:
            logger.warning("watchfiles not installed; falling back to poll-based watcher")
            self._task = asyncio.create_task(self._watch_poll())
        logger.info("config watcher started", extra={"path": self._path})

    async def stop(self) -> None:
        """Stop the file watcher."""
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("config watcher stopped")

    async def _watch_watchfiles(self) -> None:
        import watchfiles
        async for changes in watchfiles.awatch(self._path, stop_event=self._stop_event):
            if changes:
                await asyncio.sleep(_DEBOUNCE_S)
                await self._reload()

    async def _watch_poll(self, interval: float = 2.0) -> None:
        """Fallback: poll mtime every `interval` seconds."""
        import os
        last_mtime = 0.0
        try:
            last_mtime = os.path.getmtime(self._path)
        except OSError:
            pass
        while not self._stop_event.is_set():
            await asyncio.sleep(interval)
            try:
                mtime = os.path.getmtime(self._path)
            except OSError:
                continue
            if mtime != last_mtime:
                last_mtime = mtime
                await asyncio.sleep(_DEBOUNCE_S)
                await self._reload()

    async def _reload(self) -> None:
        from pyclaw.config_pkg.loader import reset, load
        reset()
        try:
            new_cfg = load()
        except Exception as exc:
            logger.error("config reload failed: %s", exc)
            return
        logger.info("config reloaded")
        for handler in self._handlers:
            try:
                result = handler(new_cfg)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.error("config change handler error: %s", exc)

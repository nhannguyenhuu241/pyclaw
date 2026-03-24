"""Skills file watcher — hot-reload on SKILL.md changes.

Mirrors Go's internal/skills/watcher.go.
Uses watchfiles (async, Rust-backed) or falls back to polling.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable, Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.skills.watcher")

_DEBOUNCE = 0.5


class SkillsWatcher:
    """Watch a skills directory for SKILL.md changes and hot-reload."""

    def __init__(self, skills_dir: str, on_change: Optional[Callable] = None) -> None:
        self._dir = Path(skills_dir)
        self._on_change = on_change
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._debounce_handle: Optional[asyncio.TimerHandle] = None

    def start(self) -> None:
        if self._running or not self._dir.exists():
            return
        self._running = True
        self._task = asyncio.create_task(self._watch(), name="skills-watcher")
        logger.info("skills.watcher_started", dir=str(self._dir))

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
            async for changes in awatch(str(self._dir)):
                if not self._running:
                    break
                changed_files = {Path(c[1]) for c in changes}
                skill_files = {f for f in changed_files if f.name.upper() == "SKILL.MD"}
                if skill_files:
                    self._schedule_reload(skill_files)
        except ImportError:
            await self._poll_loop()
        except asyncio.CancelledError:
            pass

    async def _poll_loop(self) -> None:
        import os
        mtimes: dict[str, float] = {}
        while self._running:
            await asyncio.sleep(30)
            changed = set()
            for f in self._dir.rglob("SKILL.md"):
                mtime = f.stat().st_mtime
                if str(f) not in mtimes or mtimes[str(f)] != mtime:
                    mtimes[str(f)] = mtime
                    changed.add(f)
            if changed:
                self._schedule_reload(changed)

    def _schedule_reload(self, files: set) -> None:
        if self._debounce_handle:
            self._debounce_handle.cancel()
        try:
            loop = asyncio.get_running_loop()
            self._debounce_handle = loop.call_later(
                _DEBOUNCE, lambda: asyncio.ensure_future(self._do_reload(files))
            )
        except RuntimeError:
            pass

    async def _do_reload(self, files: set) -> None:
        from pyclaw.skills.loader import load_skill_file
        reloaded = []
        for f in files:
            meta = load_skill_file(f)
            if meta:
                reloaded.append(meta)
                logger.info("skills.reloaded", slug=meta.slug, path=str(f))
        if reloaded and self._on_change:
            try:
                await self._on_change(reloaded)
            except Exception as exc:
                logger.error("skills.reload_handler_failed", error=str(exc))

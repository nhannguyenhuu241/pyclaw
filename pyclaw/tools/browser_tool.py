"""Browser automation tool — Playwright-based web browser control.

Mirrors Go's pkg/browser/ (go-rod replacement).
Uses Playwright async API for reliable cross-platform browser automation.

Install: pip install playwright && playwright install chromium
The playwright dependency is optional (lazy import).
"""
from __future__ import annotations

import asyncio
import base64
from typing import Any, Optional

from pyclaw.tools.registry import ToolResult
from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.browser")

_ACTIONS = {
    "navigate", "click", "type", "screenshot", "get_text",
    "evaluate", "wait", "select", "hover", "press_key",
    "get_title", "get_url", "go_back", "go_forward", "reload",
    "scroll", "fill", "check", "uncheck",
}

# Global browser instance (lazy init, shared across calls within a session)
_browser_instance: Optional[Any] = None
_playwright_instance: Optional[Any] = None
_browser_lock = asyncio.Lock()


async def _get_browser(headless: bool = True):
    """Get or create shared Playwright browser instance."""
    global _browser_instance, _playwright_instance
    async with _browser_lock:
        if _browser_instance is None or _browser_instance.is_connected() is False:
            try:
                from playwright.async_api import async_playwright  # type: ignore
            except ImportError:
                raise RuntimeError(
                    "playwright not installed. Run: pip install playwright && playwright install chromium"
                )
            _playwright_instance = await async_playwright().start()
            import os as _os
            # --no-sandbox required in Docker containers (no user namespaces)
            # Only add it when running in a container environment
            args = ["--disable-dev-shm-usage"]
            if _os.path.exists("/.dockerenv") or _os.environ.get("DOCKER_CONTAINER"):
                args.append("--no-sandbox")
            _browser_instance = await _playwright_instance.chromium.launch(
                headless=headless,
                args=args,
            )
    return _browser_instance


class BrowserTool:
    """Browser automation via Playwright. Actions: navigate, click, type, screenshot, get_text, evaluate."""

    def __init__(self, headless: bool = True, timeout: int = 30000) -> None:
        self._headless = headless
        self._timeout = timeout
        self._pages: dict[str, Any] = {}  # tab_id → page

    def tool_name(self) -> str:
        return "browser"

    def tool_description(self) -> str:
        return (
            "Control a web browser for automation and scraping. "
            "Actions: navigate, click, type, screenshot, get_text, evaluate, "
            "wait, select, hover, press_key, get_title, get_url, scroll, fill."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "enum": sorted(_ACTIONS),
                    "description": "Browser action to perform",
                },
                "url": {"type": "string", "description": "URL to navigate to"},
                "selector": {"type": "string", "description": "CSS selector or text"},
                "text": {"type": "string", "description": "Text to type or look for"},
                "script": {"type": "string", "description": "JavaScript to evaluate"},
                "tab": {"type": "string", "description": "Tab identifier (default: 'main')"},
                "timeout": {"type": "integer", "description": "Action timeout in ms"},
                "wait_for": {"type": "string", "description": "Condition: 'load', 'networkidle', 'domcontentloaded'"},
                "key": {"type": "string", "description": "Key to press (e.g. 'Enter', 'Tab')"},
                "value": {"type": "string", "description": "Value for select/fill actions"},
                "x": {"type": "number", "description": "X coordinate for scroll"},
                "y": {"type": "number", "description": "Y coordinate for scroll"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        action = str(arguments.get("action") or "")
        if action not in _ACTIONS:
            return ToolResult.error(f"invalid action '{action}'. Valid: {', '.join(sorted(_ACTIONS))}")

        tab = str(arguments.get("tab") or "main")
        timeout = int(arguments.get("timeout") or self._timeout)

        try:
            page = await self._get_page(tab)
            return await self._dispatch(action, arguments, page, timeout)
        except ImportError as exc:
            return ToolResult.error(str(exc))
        except Exception as exc:
            logger.warning("browser.action_failed", action=action, error=str(exc))
            return ToolResult.error(f"browser action failed: {exc}")

    async def _get_page(self, tab: str = "main") -> Any:
        browser = await _get_browser(self._headless)
        if tab not in self._pages or self._pages[tab].is_closed():
            context = await browser.new_context(
                viewport={"width": 1280, "height": 720},
                ignore_https_errors=True,
            )
            page = await context.new_page()
            page.set_default_timeout(self._timeout)
            self._pages[tab] = page
        return self._pages[tab]

    async def _dispatch(self, action: str, args: dict, page: Any, timeout: int) -> ToolResult:
        if action == "navigate":
            url = str(args.get("url") or "")
            if not url:
                return ToolResult.error("url required for navigate")
            wait_for = str(args.get("wait_for") or "domcontentloaded")
            await page.goto(url, wait_until=wait_for, timeout=timeout)
            return ToolResult.ok(f"Navigated to: {page.url}")

        elif action == "click":
            sel = str(args.get("selector") or "")
            if not sel:
                return ToolResult.error("selector required for click")
            await page.click(sel, timeout=timeout)
            return ToolResult.ok(f"Clicked: {sel}")

        elif action == "type":
            sel = str(args.get("selector") or "")
            text = str(args.get("text") or "")
            if not sel or not text:
                return ToolResult.error("selector and text required for type")
            await page.type(sel, text, timeout=timeout)
            return ToolResult.ok(f"Typed into {sel}")

        elif action == "fill":
            sel = str(args.get("selector") or "")
            value = str(args.get("value") or args.get("text") or "")
            if not sel:
                return ToolResult.error("selector required for fill")
            await page.fill(sel, value, timeout=timeout)
            return ToolResult.ok(f"Filled {sel} with value")

        elif action == "screenshot":
            data = await page.screenshot(full_page=True)
            # Save to workspace (not temp file — caller is responsible for cleanup)
            workspace = str(context.get("workspace") or "~/.goclaw/workspace")
            import uuid as _uuid
            from pathlib import Path as _Path
            wp = _Path(workspace).expanduser()
            wp.mkdir(parents=True, exist_ok=True)
            path = str(wp / f"goclaw_screenshot_{_uuid.uuid4().hex[:8]}.png")
            _Path(path).write_bytes(data)
            return ToolResult.ok(f"MEDIA:{path}")

        elif action == "get_text":
            sel = str(args.get("selector") or "body")
            text = await page.inner_text(sel, timeout=timeout)
            # Truncate to avoid huge responses
            if len(text) > 8000:
                text = text[:8000] + "\n[... truncated]"
            return ToolResult.ok(text)

        elif action == "get_title":
            return ToolResult.ok(await page.title())

        elif action == "get_url":
            return ToolResult.ok(page.url)

        elif action == "evaluate":
            script = str(args.get("script") or "")
            if not script:
                return ToolResult.error("script required for evaluate")
            result = await page.evaluate(script)
            return ToolResult.ok(str(result))

        elif action == "wait":
            sel = str(args.get("selector") or "")
            if sel:
                await page.wait_for_selector(sel, timeout=timeout)
                return ToolResult.ok(f"Element visible: {sel}")
            wait_for = str(args.get("wait_for") or "load")
            await page.wait_for_load_state(wait_for, timeout=timeout)
            return ToolResult.ok(f"Page state: {wait_for}")

        elif action == "select":
            sel = str(args.get("selector") or "")
            value = str(args.get("value") or "")
            if not sel or not value:
                return ToolResult.error("selector and value required for select")
            await page.select_option(sel, value=value, timeout=timeout)
            return ToolResult.ok(f"Selected '{value}' in {sel}")

        elif action == "hover":
            sel = str(args.get("selector") or "")
            if not sel:
                return ToolResult.error("selector required for hover")
            await page.hover(sel, timeout=timeout)
            return ToolResult.ok(f"Hovered over: {sel}")

        elif action == "press_key":
            key = str(args.get("key") or "")
            if not key:
                return ToolResult.error("key required for press_key")
            await page.keyboard.press(key)
            return ToolResult.ok(f"Pressed key: {key}")

        elif action == "go_back":
            await page.go_back(timeout=timeout)
            return ToolResult.ok(f"Navigated back to: {page.url}")

        elif action == "go_forward":
            await page.go_forward(timeout=timeout)
            return ToolResult.ok(f"Navigated forward to: {page.url}")

        elif action == "reload":
            await page.reload(timeout=timeout)
            return ToolResult.ok(f"Reloaded: {page.url}")

        elif action == "scroll":
            x = float(args.get("x") or 0)
            y = float(args.get("y") or 500)
            await page.evaluate(f"window.scrollBy({x}, {y})")
            return ToolResult.ok(f"Scrolled by ({x}, {y})")

        elif action == "check":
            sel = str(args.get("selector") or "")
            if not sel:
                return ToolResult.error("selector required for check")
            await page.check(sel, timeout=timeout)
            return ToolResult.ok(f"Checked: {sel}")

        elif action == "uncheck":
            sel = str(args.get("selector") or "")
            if not sel:
                return ToolResult.error("selector required for uncheck")
            await page.uncheck(sel, timeout=timeout)
            return ToolResult.ok(f"Unchecked: {sel}")

        return ToolResult.error(f"unhandled action: {action}")

    async def close(self) -> None:
        """Close all pages."""
        for page in self._pages.values():
            try:
                await page.close()
            except Exception:
                pass
        self._pages.clear()

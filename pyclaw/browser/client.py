"""Playwright-based browser automation.

Replaces go-rod (CDP). Requires playwright:
    pip install playwright && playwright install chromium
"""
from __future__ import annotations

from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.browser")


class BrowserPage:
    """Wrapper around a Playwright page."""

    def __init__(self, page) -> None:
        self._page = page

    async def goto(self, url: str, wait_until: str = "networkidle") -> None:
        await self._page.goto(url, wait_until=wait_until)

    async def content(self) -> str:
        return await self._page.content()

    async def text(self) -> str:
        return await self._page.inner_text("body")

    async def screenshot(self, path: Optional[str] = None) -> bytes:
        return await self._page.screenshot(path=path, full_page=True)

    async def evaluate(self, expression: str) -> object:
        return await self._page.evaluate(expression)

    async def click(self, selector: str) -> None:
        await self._page.click(selector)

    async def fill(self, selector: str, value: str) -> None:
        await self._page.fill(selector, value)

    async def close(self) -> None:
        await self._page.close()


class BrowserClient:
    """Manages a Playwright browser instance."""

    def __init__(self, headless: bool = True, timeout: int = 30000) -> None:
        self._headless = headless
        self._timeout = timeout
        self._playwright = None
        self._browser = None

    async def start(self) -> None:
        try:
            from playwright.async_api import async_playwright  # type: ignore
        except ImportError:
            raise RuntimeError("playwright not installed — pip install playwright && playwright install chromium")

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=self._headless)
        logger.info("browser.started", headless=self._headless)

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("browser.stopped")

    async def new_page(self) -> BrowserPage:
        if not self._browser:
            await self.start()
        context = await self._browser.new_context(
            viewport={"width": 1280, "height": 720},
        )
        page = await context.new_page()
        page.set_default_timeout(self._timeout)
        return BrowserPage(page)

    async def fetch(self, url: str) -> str:
        """Fetch URL and return page text content."""
        page = await self.new_page()
        try:
            await page.goto(url)
            return await page.text()
        finally:
            await page.close()

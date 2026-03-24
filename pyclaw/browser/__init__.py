"""Browser automation — Playwright-based CDP.

Mirrors Go's pkg/browser/ (go-rod replacement).
Requires: pip install playwright && playwright install chromium
"""
from pyclaw.browser.client import BrowserClient, BrowserPage

__all__ = ["BrowserClient", "BrowserPage"]

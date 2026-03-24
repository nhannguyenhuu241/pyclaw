"""Web search tool — DuckDuckGo + Brave API.

Mirrors Go's internal/tools/web_search.go + web_search_ddg.go + web_search_brave.go.
Uses GOCLAW_BRAVE_API_KEY env if set, otherwise falls back to DDG HTML scraping.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

from pyclaw.tools.registry import ToolResult

_DDG_URL = "https://html.duckduckgo.com/html/"
_BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"


class WebSearchTool:
    def __init__(self, brave_api_key: str = "") -> None:
        self._brave_key = brave_api_key or os.environ.get("GOCLAW_BRAVE_API_KEY", "")

    def tool_name(self) -> str:
        return "web_search"

    def tool_description(self) -> str:
        return "Search the web for information. Returns title, URL and snippet for top results."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "num_results": {
                    "type": "integer",
                    "description": "Number of results (1-10). Default: 5",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        query = str(arguments.get("query") or "")
        num_results = min(int(arguments.get("num_results") or 5), 10)

        if not query:
            return ToolResult.error("query is required")

        try:
            if self._brave_key:
                results = await self._brave_search(query, num_results)
            else:
                results = await self._ddg_search(query, num_results)
        except Exception as exc:
            return ToolResult.error(f"search failed: {exc}")

        if not results:
            return ToolResult.ok("No results found.")

        lines = [f"Search results for: {query}\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. {r['title']}")
            lines.append(f"   URL: {r['url']}")
            if r.get("snippet"):
                lines.append(f"   {r['snippet']}")
            lines.append("")
        return ToolResult.ok("\n".join(lines))

    async def _brave_search(self, query: str, num: int) -> list[dict]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                _BRAVE_URL,
                params={"q": query, "count": num},
                headers={"Accept": "application/json", "X-Subscription-Token": self._brave_key},
            )
            resp.raise_for_status()
            data = resp.json()
            results = []
            for item in data.get("web", {}).get("results", [])[:num]:
                results.append({
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "snippet": item.get("description", ""),
                })
            return results

    async def _ddg_search(self, query: str, num: int) -> list[dict]:
        """DuckDuckGo HTML scraping fallback."""
        try:
            from bs4 import BeautifulSoup  # type: ignore
        except ImportError:
            return [{"title": "Search unavailable", "url": "", "snippet": "Install beautifulsoup4 for DDG search"}]

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _DDG_URL,
                data={"q": query, "b": ""},
                headers={"User-Agent": "Mozilla/5.0 (compatible; pyclaw)"},
                follow_redirects=True,
            )
            soup = BeautifulSoup(resp.text, "html.parser")
            results = []
            for result in soup.select(".result")[:num]:
                title_el = result.select_one(".result__title")
                url_el = result.select_one(".result__url")
                snippet_el = result.select_one(".result__snippet")
                if title_el:
                    results.append({
                        "title": title_el.get_text(strip=True),
                        "url": url_el.get_text(strip=True) if url_el else "",
                        "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                    })
            return results

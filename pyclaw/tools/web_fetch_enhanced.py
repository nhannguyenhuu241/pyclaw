"""Enhanced web_fetch with content extraction — HTML → clean markdown.

Mirrors Go's internal/tools/web_fetch_extractor.go + web_fetch_convert.go.

Extraction chain (in order):
1. readability/trafilatura (if installed) — best quality
2. BeautifulSoup article extraction — good for most pages
3. Raw text fallback — always available

Security: SSRF protection via _is_private_url from builtin.py.
"""
from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import httpx

from pyclaw.tools.builtin import _is_private_url
from pyclaw.tools.registry import ToolResult

_MAX_CONTENT = 50_000  # chars
_USER_AGENT = "Mozilla/5.0 (compatible; GoClaw/1.0; +https://goclaw.io)"


async def fetch_url(url: str, timeout: float = 30.0) -> tuple[Optional[bytes], Optional[str], Optional[str]]:
    """Fetch URL. Returns (content_bytes, content_type, error)."""
    if _is_private_url(url):
        return None, None, "SSRF: blocked URL"
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=True,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            ct = resp.headers.get("content-type", "text/html").split(";")[0].strip()
            return resp.content, ct, None
    except Exception as exc:
        return None, None, str(exc)


def extract_content(html: str, url: str = "") -> str:
    """Extract readable text content from HTML using best available method."""
    # Try trafilatura (best quality)
    try:
        import trafilatura  # type: ignore
        result = trafilatura.extract(html, include_links=False, include_images=False)
        if result and len(result) > 100:
            return result
    except ImportError:
        pass

    # Try readability
    try:
        from readability import Document  # type: ignore
        doc = Document(html)
        return _html_to_text(doc.summary())
    except ImportError:
        pass

    # Use defuddle-style cleaner (built-in, no extra deps needed)
    try:
        from pyclaw.tools.web_fetch_cleaner import clean_html
        cleaned = clean_html(html)
        if cleaned and len(cleaned) > 50:
            return cleaned
    except Exception:
        pass

    # BeautifulSoup fallback
    try:
        from bs4 import BeautifulSoup  # type: ignore
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        main = soup.find("main") or soup.find("article") or soup.find(class_=re.compile(r"content|article|post|main"))
        if main:
            return main.get_text(separator="\n", strip=True)
        return soup.get_text(separator="\n", strip=True)
    except ImportError:
        pass

    # Raw text fallback
    return _html_to_text(html)


def _html_to_text(html: str) -> str:
    """Simple HTML to text conversion."""
    # Remove tags
    text = re.sub(r"<[^>]+>", " ", html)
    # Decode HTML entities
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")
    # Normalize whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def html_to_markdown(html: str, base_url: str = "") -> str:
    """Convert HTML to Markdown format."""
    try:
        import markdownify  # type: ignore
        return markdownify.markdownify(html, heading_style="ATX", strip=["script", "style"])
    except ImportError:
        pass
    return extract_content(html, base_url)


class WebFetchEnhancedTool:
    """Fetch URL content with content extraction and HTML→Markdown conversion.

    Mirrors Go's web_fetch.go + web_fetch_extractor.go with extraction chain.
    """

    def tool_name(self) -> str:
        return "web_fetch"

    def tool_description(self) -> str:
        return (
            "Fetch content from a URL. Returns clean extracted text or markdown. "
            "Handles HTML pages, JSON APIs, plain text. "
            "Security: SSRF-protected (no internal network access)."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "URL to fetch"},
                "format": {
                    "type": "string",
                    "enum": ["text", "markdown", "raw"],
                    "description": "Output format: text (default), markdown, raw (HTML/JSON)",
                },
                "max_chars": {
                    "type": "integer",
                    "description": f"Max characters to return (default: {_MAX_CONTENT})",
                },
                "selector": {
                    "type": "string",
                    "description": "CSS selector to extract specific element (optional)",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        url = str(arguments.get("url") or "")
        fmt = str(arguments.get("format") or "text")
        max_chars = int(arguments.get("max_chars") or _MAX_CONTENT)
        selector = str(arguments.get("selector") or "")

        if not url:
            return ToolResult.error("url is required")
        if not url.startswith(("http://", "https://")):
            return ToolResult.error("URL must start with http:// or https://")

        content_bytes, content_type, err = await fetch_url(url)
        if err:
            return ToolResult.error(f"fetch failed: {err}")
        if not content_bytes:
            return ToolResult.error("empty response")

        # Handle content type
        ct = content_type or "text/html"
        if "json" in ct:
            try:
                import json
                data = json.loads(content_bytes)
                text = json.dumps(data, indent=2, ensure_ascii=False)
            except Exception:
                text = content_bytes.decode("utf-8", errors="replace")
        elif "html" in ct or not ct:
            html = content_bytes.decode("utf-8", errors="replace")
            if selector:
                try:
                    from bs4 import BeautifulSoup  # type: ignore
                    soup = BeautifulSoup(html, "html.parser")
                    el = soup.select_one(selector)
                    html = str(el) if el else html
                except ImportError:
                    pass
            if fmt == "markdown":
                text = html_to_markdown(html, url)
            elif fmt == "raw":
                text = html
            else:
                text = extract_content(html, url)
        else:
            text = content_bytes.decode("utf-8", errors="replace")

        # Normalize and truncate
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if len(text) > max_chars:
            text = text[:max_chars] + f"\n\n[... truncated at {max_chars} chars. URL: {url}]"

        if not text:
            return ToolResult.ok(f"[No extractable content at {url}]")

        return ToolResult.ok(f"URL: {url}\n\n{text}")

"""Web fetch HTML cleaner — convert HTML to clean readable text.

Mirrors Go's internal/tools/web_fetch_convert.go + web_fetch_extractor_defuddle.go.
Provides a defuddle-style HTML cleaning pipeline:
1. Remove navigation, ads, sidebars, footers
2. Extract main content area
3. Convert to clean markdown
4. Normalize whitespace
"""
from __future__ import annotations

import re
from typing import Optional


# Tags to completely remove (including content)
_REMOVE_TAGS = frozenset({
    "script", "style", "noscript", "iframe", "svg", "path",
    "nav", "footer", "header", "aside", "form",
    "button", "input", "select", "textarea",
    "ad", "advertisement",
})

# Classes/IDs to strip (nav/ad/sidebar patterns)
_STRIP_PATTERNS = re.compile(
    r"(?i)(nav|navbar|navigation|sidebar|footer|header|cookie|banner|"
    r"advertisement|ad-|ads-|promo|popup|modal|overlay|share|social|"
    r"comments?|breadcrumb|pagination|related|recommendation)",
)


def clean_html(html: str) -> str:
    """Clean HTML to extract main readable content."""
    try:
        from bs4 import BeautifulSoup  # type: ignore
    except ImportError:
        return _strip_html_simple(html)

    soup = BeautifulSoup(html, "html.parser")

    # Remove junk elements by tag
    for tag in soup.find_all(_REMOVE_TAGS):
        tag.decompose()

    # Remove elements with nav/ad class names
    for tag in soup.find_all(class_=_STRIP_PATTERNS):
        tag.decompose()
    for tag in soup.find_all(id=_STRIP_PATTERNS):
        tag.decompose()

    # Try to find main content
    main = (
        soup.find("main") or
        soup.find("article") or
        soup.find(class_=re.compile(r"(?i)(content|article|post|entry|story|text|body)")) or
        soup.find(id=re.compile(r"(?i)(content|article|main|post|story)")) or
        soup.body or
        soup
    )

    return _to_clean_text(main)


def _to_clean_text(element) -> str:
    """Convert BS4 element to clean text with minimal markdown."""
    lines = []
    for elem in element.descendants:
        if not hasattr(elem, "name"):
            # Text node
            text = str(elem).strip()
            if text:
                lines.append(text)
        elif elem.name in ("h1", "h2", "h3"):
            text = elem.get_text(strip=True)
            if text:
                level = int(elem.name[1])
                lines.append(f"\n{'#' * level} {text}\n")
        elif elem.name == "p":
            text = elem.get_text(" ", strip=True)
            if text:
                lines.append(f"\n{text}\n")
        elif elem.name in ("li",):
            text = elem.get_text(" ", strip=True)
            if text:
                lines.append(f"- {text}")
        elif elem.name in ("code", "pre"):
            text = elem.get_text(strip=True)
            if text:
                lines.append(f"\n```\n{text}\n```\n")
        elif elem.name == "a":
            href = elem.get("href", "")
            text = elem.get_text(strip=True)
            if text and href and href.startswith("http"):
                lines.append(f"[{text}]({href})")

    result = " ".join(lines)
    # Normalize whitespace
    result = re.sub(r" +", " ", result)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def _strip_html_simple(html: str) -> str:
    """Fallback: simple regex-based HTML stripping."""
    # Remove scripts and styles first
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove all tags
    text = re.sub(r"<[^>]+>", " ", html)
    # Decode common entities
    text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            .replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " "))
    # Normalize whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_article_title(html: str) -> Optional[str]:
    """Extract the page title from HTML."""
    # Try og:title
    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html)
    if m:
        return m.group(1).strip()
    # Try <title>
    m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Try h1
    m = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.IGNORECASE)
    if m:
        return re.sub(r"<[^>]+>", "", m.group(1)).strip()
    return None

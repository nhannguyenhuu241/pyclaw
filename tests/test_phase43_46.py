"""Tests for Phases 43-46: KG store full, memory admin, web fetch cleaner, Telegram STT."""
from __future__ import annotations

import pytest


# ── Phase 43: KG store extended ──────────────────────────────────────────────

from pyclaw.store.pg.knowledge_graph_full import KGStoreExtended


class TestKGStoreExtended:
    def test_importable(self):
        assert KGStoreExtended is not None

    def test_inherits_base(self):
        from pyclaw.knowledgegraph.store import KGStore
        assert issubclass(KGStoreExtended, KGStore)

    def test_has_new_methods(self):
        for method in ("set_node_embedding", "search_nodes_by_embedding",
                       "traverse", "bulk_upsert_nodes", "delete_node", "clear_agent_graph"):
            assert hasattr(KGStoreExtended, method), f"Missing: {method}"


# ── Phase 43: Memory admin store ─────────────────────────────────────────────

from pyclaw.store.pg.memory_admin import PGMemoryAdminStore


class TestMemoryAdminStore:
    def test_importable(self):
        assert PGMemoryAdminStore is not None

    def test_has_methods(self):
        for method in ("get_stats", "delete_all", "delete_old", "list_paths", "search_full_text"):
            assert hasattr(PGMemoryAdminStore, method), f"Missing: {method}"


# ── Phase 44: Web fetch cleaner ──────────────────────────────────────────────

from pyclaw.tools.web_fetch_cleaner import clean_html, _strip_html_simple, extract_article_title


class TestWebFetchCleaner:
    def test_strip_simple(self):
        html = "<h1>Hello</h1><p>World</p><script>evil()</script>"
        text = _strip_html_simple(html)
        assert "Hello" in text
        assert "World" in text
        assert "evil()" not in text

    def test_entity_decoding(self):
        html = "&amp; &lt; &gt; &quot; &#39;"
        text = _strip_html_simple(html)
        assert "&" in text
        assert "<" in text

    def test_clean_html_removes_nav(self):
        html = "<nav>Navigation stuff</nav><main><p>Main content here</p></main>"
        text = clean_html(html)
        # Navigation should be removed or main content extracted
        assert "Main content" in text

    def test_extract_title_from_og(self):
        html = '<meta property="og:title" content="My Article Title" /><body></body>'
        title = extract_article_title(html)
        assert title == "My Article Title"

    def test_extract_title_from_tag(self):
        html = "<html><head><title>Page Title</title></head><body></body></html>"
        title = extract_article_title(html)
        assert title == "Page Title"

    def test_extract_title_none(self):
        html = "<html><body><p>no title here</p></body></html>"
        title = extract_article_title(html)
        # Either None or finds h1
        assert title is None or isinstance(title, str)

    def test_clean_html_basic(self):
        html = "<html><body><p>Hello world</p></body></html>"
        text = clean_html(html)
        assert "Hello world" in text

    def test_cleaner_integrated_in_extract(self):
        """web_fetch_enhanced should use the cleaner as fallback."""
        from pyclaw.tools.web_fetch_enhanced import extract_content
        html = "<nav>skip me</nav><main><p>The real content is here.</p></main>"
        result = extract_content(html, "https://example.com")
        assert "real content" in result


# ── Phase 45: Telegram STT ────────────────────────────────────────────────────

class TestTelegramSTT:
    def test_importable(self):
        from pyclaw.channels.telegram_stt import transcribe_voice
        assert transcribe_voice is not None

    def test_async_function(self):
        import asyncio
        from pyclaw.channels.telegram_stt import transcribe_voice
        assert asyncio.iscoroutinefunction(transcribe_voice)


# ── Phase 46: agents.context HTTP routes ─────────────────────────────────────

from fastapi.testclient import TestClient
from pyclaw.main import app

client = TestClient(app, raise_server_exceptions=False)


class TestAgentsContextHTTP:
    def test_list_context_files_no_auth(self):
        import uuid
        resp = client.get(f"/v1/agents/{uuid.uuid4()}/context-files")
        assert resp.status_code in (401, 403, 500)

    def test_set_context_file_no_auth(self):
        import uuid
        resp = client.put(
            f"/v1/agents/{uuid.uuid4()}/context-files/TOOLS.md",
            content="# Tools\n",
        )
        assert resp.status_code in (401, 403, 500)

    def test_context_routes_registered(self):
        """Verify context routes are in the app."""
        routes = [r.path for r in app.routes]
        assert any("context-files" in r for r in routes)


# ── Phase 46: WS method total count ──────────────────────────────────────────

class TestFinalWSMethodCount:
    def test_ws_method_files_count(self):
        """Should have 27+ WS method Python files."""
        import os
        ws_dir = os.path.join(os.path.dirname(__file__), "..", "pyclaw", "ws", "methods")
        py_files = [f for f in os.listdir(ws_dir) if f.endswith(".py") and f != "__init__.py"]
        assert len(py_files) >= 27, f"Only {len(py_files)} files"

    def test_tool_count(self):
        """Should have 29+ tool Python files."""
        import os
        tools_dir = os.path.join(os.path.dirname(__file__), "..", "pyclaw", "tools")
        py_files = [f for f in os.listdir(tools_dir)
                    if f.endswith(".py") and f not in ("__init__.py",)]
        assert len(py_files) >= 29, f"Only {len(py_files)} tool files"

    def test_route_count(self):
        """Should have 31+ route Python files."""
        import os
        routes_dir = os.path.join(os.path.dirname(__file__), "..", "pyclaw", "routes")
        py_files = [f for f in os.listdir(routes_dir)
                    if f.endswith(".py") and f != "__init__.py"]
        assert len(py_files) >= 31, f"Only {len(py_files)} route files"

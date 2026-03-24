"""Phase 49-52 tests: store factory, provider registry, channels format, workspace utils."""
from __future__ import annotations

import asyncio
import pytest


# ── Store factory (Phase 49) ─────────────────────────────────────────────────

from pyclaw.store.factory import Stores, StoreConfig, set_stores, get_stores


class TestStoreFactory:
    def test_stores_creation(self):
        """Stores can be instantiated without a pool."""
        from unittest.mock import MagicMock
        pool = MagicMock()
        s = Stores(pool=pool)
        assert s.pool is pool
        assert s.sessions is None

    def test_set_get_stores(self):
        from unittest.mock import MagicMock
        pool = MagicMock()
        stores = Stores(pool=pool)
        set_stores(stores)
        assert get_stores() is stores

    def test_store_config(self):
        cfg = StoreConfig(postgres_dsn="postgres://localhost/test", encryption_key="key")
        assert cfg.postgres_dsn == "postgres://localhost/test"
        assert cfg.encryption_key == "key"


# ── Provider registry (Phase 52) ────────────────────────────────────────────

from pyclaw.providers.registry import ProviderRegistry, MASTER_TENANT_ID
from uuid import UUID


class MockProvider:
    def __init__(self, name: str) -> None:
        self._name = name
        self.closed = False

    @property
    def name(self) -> str:
        return self._name

    def close(self):
        self.closed = True


class TestProviderRegistry:
    @pytest.mark.asyncio
    async def test_register_and_get(self):
        reg = ProviderRegistry()
        p = MockProvider("anthropic")
        await reg.register(p)
        got = reg.get(None, "anthropic")
        assert got is p

    @pytest.mark.asyncio
    async def test_get_unknown_returns_none(self):
        reg = ProviderRegistry()
        assert reg.get(None, "nonexistent") is None

    @pytest.mark.asyncio
    async def test_get_or_raise(self):
        reg = ProviderRegistry()
        with pytest.raises(ValueError, match="provider not found"):
            reg.get_or_raise(None, "missing")

    @pytest.mark.asyncio
    async def test_list_providers(self):
        reg = ProviderRegistry()
        await reg.register(MockProvider("openai"))
        await reg.register(MockProvider("anthropic"))
        names = reg.list(None)
        assert "anthropic" in names
        assert "openai" in names

    @pytest.mark.asyncio
    async def test_tenant_override(self):
        reg = ProviderRegistry()
        master_p = MockProvider("openai")
        await reg.register(master_p)

        tenant_id = UUID("11111111-1111-1111-1111-111111111111")
        tenant_p = MockProvider("openai")
        await reg.register_for_tenant(tenant_id, tenant_p)

        # Tenant-specific should be returned for that tenant
        got = reg.get_for_tenant(tenant_id, "openai")
        assert got is tenant_p

        # Master tenant still returns master's
        got_master = reg.get_for_tenant(MASTER_TENANT_ID, "openai")
        assert got_master is master_p

    @pytest.mark.asyncio
    async def test_unregister(self):
        reg = ProviderRegistry()
        p = MockProvider("openai")
        await reg.register(p)
        await reg.unregister("openai")
        assert reg.get(None, "openai") is None

    @pytest.mark.asyncio
    async def test_close_calls_provider_close(self):
        reg = ProviderRegistry()
        p = MockProvider("anthropic")
        await reg.register(p)
        await reg.close()
        assert p.closed

    @pytest.mark.asyncio
    async def test_replace_calls_old_close(self):
        reg = ProviderRegistry()
        old = MockProvider("openai")
        await reg.register(old)
        new = MockProvider("openai")
        await reg.register(new)
        assert old.closed

    @pytest.mark.asyncio
    async def test_list_for_tenant_with_fallback(self):
        reg = ProviderRegistry()
        await reg.register(MockProvider("base-provider"))
        tenant_id = UUID("22222222-2222-2222-2222-222222222222")
        await reg.register_for_tenant(tenant_id, MockProvider("tenant-only"))
        names = reg.list_for_tenant(tenant_id)
        assert "base-provider" in names
        assert "tenant-only" in names


# ── Channels format — md_to_zalo (Phase 50) ──────────────────────────────────

from pyclaw.channels.format import md_to_zalo


class TestMdToZalo:
    def test_strips_bold(self):
        result = md_to_zalo("**bold text**")
        assert "**" not in result
        assert "bold text" in result

    def test_strips_bold_italic(self):
        # ***bold-italic*** → stripped
        result = md_to_zalo("***bold-italic***")
        assert "***" not in result
        assert "bold-italic" in result

    def test_strips_header(self):
        result = md_to_zalo("# My Header")
        assert "#" not in result
        assert "My Header" in result

    def test_inline_code_stripped(self):
        result = md_to_zalo("`code`")
        assert "`" not in result
        assert "code" in result

    def test_fenced_code_content_kept(self):
        result = md_to_zalo("```python\nprint('hello')\n```")
        assert "print('hello')" in result
        assert "```" not in result

    def test_link_formatted(self):
        result = md_to_zalo("[click here](https://example.com)")
        assert "click here" in result
        assert "https://example.com" in result
        assert "[" not in result

    def test_image_removed(self):
        result = md_to_zalo("![alt text](https://img.example.com/img.png)")
        assert "![" not in result
        assert "img.png" not in result

    def test_bullet_to_unicode(self):
        result = md_to_zalo("- item one\n- item two")
        assert "•" in result

    def test_empty_string(self):
        assert md_to_zalo("") == ""

    def test_plain_text_unchanged(self):
        text = "Hello world, this is plain text."
        assert md_to_zalo(text) == text


# ── Workspace dir utils (Phase 51) ──────────────────────────────────────────

from pyclaw.tools.workspace_dir import (
    workspace_dir, is_shared_workspace, is_blocked_extension,
    MAX_FILE_SIZE_BYTES, MAX_FILES_PER_SCOPE,
)
from uuid import UUID as _UUID


class TestWorkspaceDir:
    def test_creates_directory(self, tmp_path):
        team_id = _UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
        path = workspace_dir(str(tmp_path), team_id)
        import os
        assert os.path.isdir(path)
        assert str(team_id) in path

    def test_with_chat_id(self, tmp_path):
        team_id = _UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
        path = workspace_dir(str(tmp_path), team_id, "chat-123")
        assert "chat-123" in path

    def test_shared_workspace_false_by_default(self):
        assert not is_shared_workspace(None)
        assert not is_shared_workspace("{}")

    def test_shared_workspace_true(self):
        import json
        data = json.dumps({"workspace_scope": "shared"})
        assert is_shared_workspace(data)

    def test_shared_workspace_dict(self):
        assert is_shared_workspace({"workspace_scope": "shared"})

    def test_blocked_extension(self):
        assert is_blocked_extension("malware.exe")
        assert is_blocked_extension("script.sh")
        assert is_blocked_extension("deploy.bat")

    def test_allowed_extension(self):
        assert not is_blocked_extension("document.txt")
        assert not is_blocked_extension("image.png")
        assert not is_blocked_extension("code.py")

    def test_constants(self):
        assert MAX_FILE_SIZE_BYTES == 10 * 1024 * 1024
        assert MAX_FILES_PER_SCOPE == 100

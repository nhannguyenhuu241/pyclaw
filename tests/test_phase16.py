"""Tests for Phase 16: channels advanced features."""
from __future__ import annotations

import pytest


class TestTypingIndicator:
    def test_importable(self):
        from pyclaw.channels.typing import TypingIndicator
        assert TypingIndicator is not None

    @pytest.mark.asyncio
    async def test_start_stop_noop_channel(self):
        """TypingIndicator with a channel that has no send_typing should not raise."""
        from pyclaw.channels.typing import TypingIndicator

        class FakeChannel:
            pass

        indicator = TypingIndicator(FakeChannel(), "123")
        await indicator.start()
        assert indicator._task is not None
        await indicator.stop()


class TestAttachments:
    def test_importable(self):
        from pyclaw.channels.attachments import MediaAttachment, download_url, guess_mime
        assert MediaAttachment is not None

    def test_guess_mime(self):
        from pyclaw.channels.attachments import guess_mime
        assert "image/png" in guess_mime("test.png")
        assert "application/pdf" in guess_mime("doc.pdf")
        # .xyz has a known MIME type or falls back to octet-stream
        result = guess_mime("unknown.xyz")
        assert isinstance(result, str) and len(result) > 0

    def test_media_attachment(self):
        from pyclaw.channels.attachments import MediaAttachment
        ma = MediaAttachment(filename="test.jpg", data=b"\xff\xd8", mime_type="image/jpeg")
        assert ma.filename == "test.jpg"
        assert ma.mime_type == "image/jpeg"


class TestTelegramAdvanced:
    def test_channel_has_send_typing(self):
        from pyclaw.channels.telegram import TelegramChannel
        ch = TelegramChannel("test", "fake-token")
        assert hasattr(ch, "send_typing")

    def test_channel_has_edit_message(self):
        from pyclaw.channels.telegram import TelegramChannel
        ch = TelegramChannel("test", "fake-token")
        assert hasattr(ch, "edit_message")

    def test_channel_has_inline_keyboard(self):
        from pyclaw.channels.telegram import TelegramChannel
        ch = TelegramChannel("test", "fake-token")
        assert hasattr(ch, "send_inline_keyboard")

    def test_channel_has_get_profile(self):
        from pyclaw.channels.telegram import TelegramChannel
        ch = TelegramChannel("test", "fake-token")
        assert hasattr(ch, "get_profile")

    def test_allowed_updates_expanded(self):
        """Poll should include callback_query in allowed_updates."""
        from pyclaw.channels.telegram import TelegramChannel
        import inspect
        src = inspect.getsource(TelegramChannel._poll_once)
        assert "callback_query" in src


class TestDiscordAdvanced:
    def test_has_send_typing(self):
        from pyclaw.channels.discord import DiscordChannel
        ch = DiscordChannel("test", "fake-token")
        assert hasattr(ch, "send_typing")

    def test_has_send_embed(self):
        from pyclaw.channels.discord import DiscordChannel
        ch = DiscordChannel("test", "fake-token")
        assert hasattr(ch, "send_embed")

    def test_has_get_profile(self):
        from pyclaw.channels.discord import DiscordChannel
        ch = DiscordChannel("test", "fake-token")
        assert hasattr(ch, "get_profile")


class TestSlackAdvanced:
    def test_has_send_blocks(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "fake-token")
        assert hasattr(ch, "send_blocks")

    def test_has_get_profile(self):
        from pyclaw.channels.slack import SlackChannel
        ch = SlackChannel("test", "fake-token")
        assert hasattr(ch, "get_profile")


class TestWhatsAppAdvanced:
    def test_has_send_media(self):
        from pyclaw.channels.whatsapp import WhatsAppChannel
        ch = WhatsAppChannel("test", "phone-id", "token")
        assert hasattr(ch, "send_media")

    def test_has_send_typing(self):
        from pyclaw.channels.whatsapp import WhatsAppChannel
        ch = WhatsAppChannel("test", "phone-id", "token")
        assert hasattr(ch, "send_typing")

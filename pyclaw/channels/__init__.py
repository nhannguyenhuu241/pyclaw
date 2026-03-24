"""Channels package — messaging platform integrations."""
from pyclaw.channels.protocol import Channel, InboundMessage
from pyclaw.channels.manager import ChannelManager, get_channel_manager, init_channel_manager
from pyclaw.channels.format import md_to_telegram, md_to_discord, md_to_slack, md_to_zalo, chunk_text

__all__ = [
    "Channel", "InboundMessage",
    "ChannelManager", "get_channel_manager", "init_channel_manager",
    "md_to_telegram", "md_to_discord", "md_to_slack", "md_to_zalo", "chunk_text",
]

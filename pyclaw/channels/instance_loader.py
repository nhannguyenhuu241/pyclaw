"""Load and instantiate channel instances from database.

Mirrors Go internal/channels/instance_loader.go (simplified).
Reads channel_instances rows, decrypts credentials, and constructs
the appropriate Channel implementation objects.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import asyncpg

from pyclaw.store.pg.channel_instances import PGChannelInstanceStore

logger = logging.getLogger("pyclaw.channels.instance_loader")


async def load_channel_instances(
    pool: asyncpg.Pool,
    encryption_key: str = "",
) -> list[dict]:
    """Load all enabled channel instances from DB.

    Returns a list of channel config dicts with credentials decrypted
    (if an encryption_key is supplied).
    """
    store = PGChannelInstanceStore(pool, enc_key=encryption_key)
    try:
        rows = await store.list_enabled()
        result = []
        for row in rows:
            if hasattr(row, "__dict__"):
                d = vars(row)
            elif hasattr(row, "_asdict"):
                d = dict(row._asdict())
            else:
                try:
                    d = dict(row)
                except TypeError:
                    d = {k: getattr(row, k) for k in dir(row) if not k.startswith("_")}
            # Normalise UUIDs to str for downstream consumers
            for key in ("id", "agent_id", "tenant_id"):
                if key in d and d[key] is not None:
                    d[key] = str(d[key])
            result.append(d)
        logger.info("instance_loader.loaded", count=len(result))
        return result
    except Exception as exc:
        logger.error("instance_loader.load_failed", error=str(exc))
        return []


def build_channel_from_config(
    config: dict,
    encryption_key: str = "",
) -> Optional[Any]:
    """Instantiate the appropriate Channel object from a DB config dict.

    Supports telegram, feishu/lark, slack, discord, zalo, whatsapp.
    Returns a Channel instance or None if the type is not recognised.
    """
    channel_type: str = (config.get("channel_type") or "").lower()
    credentials: dict = config.get("credentials") or {}
    cfg: dict = config.get("config") or {}
    name: str = config.get("name") or config.get("id") or ""

    try:
        if channel_type in ("telegram",):
            from pyclaw.channels.telegram import TelegramChannel
            token = credentials.get("bot_token", "")
            if not token:
                logger.warning("instance_loader.missing_token", name=name, type=channel_type)
                return None
            return TelegramChannel(name=name, token=token, config=cfg)

        if channel_type in ("feishu", "lark"):
            from pyclaw.channels.feishu import FeishuChannel
            return FeishuChannel(name=name, credentials=credentials, config=cfg)

        if channel_type == "slack":
            from pyclaw.channels.slack import SlackChannel
            return SlackChannel(name=name, credentials=credentials, config=cfg)

        if channel_type == "discord":
            from pyclaw.channels.discord import DiscordChannel
            return DiscordChannel(name=name, credentials=credentials, config=cfg)

        if channel_type in ("zalo_oa", "zalo"):
            from pyclaw.channels.zalo_oa import ZaloOAChannel
            return ZaloOAChannel(name=name, credentials=credentials, config=cfg)

        if channel_type == "whatsapp":
            from pyclaw.channels.whatsapp import WhatsAppChannel
            return WhatsAppChannel(name=name, credentials=credentials, config=cfg)

        logger.warning("instance_loader.unsupported_type", name=name, type=channel_type)
        return None

    except ImportError as exc:
        logger.warning(
            "instance_loader.import_failed",
            name=name,
            type=channel_type,
            error=str(exc),
        )
        return None
    except Exception as exc:
        logger.error(
            "instance_loader.build_failed",
            name=name,
            type=channel_type,
            error=str(exc),
        )
        return None

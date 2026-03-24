"""Contact collector — collects channel contact info for CRM."""
from __future__ import annotations
import logging
from typing import Optional

logger = logging.getLogger("pyclaw.store.contact_collector")


class ContactCollector:
    """Collects and upserts channel contact information."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    async def collect(
        self,
        channel: str,
        platform_id: str,
        display_name: str,
        tenant_id,
        metadata: dict = None,
    ) -> Optional[dict]:
        """Upsert a channel contact and return the record."""
        if not self._pool:
            return None
        try:
            from pyclaw.store.pg.channel_contacts import ChannelContactsMixin

            class _Store(ChannelContactsMixin):
                def __init__(self, pool):
                    self.pool = pool

            store = _Store(self._pool)
            await store.upsert_contact(channel, platform_id, display_name, tenant_id, metadata)
            return await store.get_contact(channel, platform_id, tenant_id)
        except Exception as exc:
            logger.debug("contact_collector: %s", exc)
            return None


__all__ = ["ContactCollector"]

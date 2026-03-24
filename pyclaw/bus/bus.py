"""Message bus implementation — mirrors Go internal/bus/bus.go."""
from __future__ import annotations
import asyncio
import logging
from pyclaw.bus.types import InboundMessage, OutboundMessage, Event, MessageHandler, EventHandler

logger = logging.getLogger("pyclaw.bus")


class MessageBus:
    """Routes messages between channels and the agent runtime.

    Thread-safe asyncio-based implementation mirroring Go's bus.MessageBus.
    """

    def __init__(self, inbound_size: int = 500, outbound_size: int = 500):
        self._inbound: asyncio.Queue[InboundMessage] = asyncio.Queue(maxsize=inbound_size)
        self._outbound: asyncio.Queue[OutboundMessage] = asyncio.Queue(maxsize=outbound_size)
        self._handlers: dict[str, MessageHandler] = {}
        self._subscribers: dict[str, EventHandler] = {}
        self._lock = asyncio.Lock()

    def publish_inbound(self, msg: InboundMessage) -> None:
        try:
            self._inbound.put_nowait(msg)
        except asyncio.QueueFull:
            logger.warning("inbound queue full, dropping message from %s", msg.channel)

    async def consume_inbound(self) -> InboundMessage:
        return await self._inbound.get()

    def try_publish_inbound(self, msg: InboundMessage) -> bool:
        try:
            self._inbound.put_nowait(msg)
            return True
        except asyncio.QueueFull:
            return False

    def publish_outbound(self, msg: OutboundMessage) -> None:
        try:
            self._outbound.put_nowait(msg)
        except asyncio.QueueFull:
            logger.warning("outbound queue full, dropping message to %s", msg.channel)

    async def consume_outbound(self) -> OutboundMessage:
        return await self._outbound.get()

    def subscribe_outbound(self, ctx=None) -> tuple[OutboundMessage, bool]:
        """Non-async: try to get from outbound queue."""
        try:
            return self._outbound.get_nowait(), True
        except asyncio.QueueEmpty:
            return OutboundMessage(), False

    def register_handler(self, channel: str, handler: MessageHandler) -> None:
        self._handlers[channel] = handler

    def subscribe(self, subscriber_id: str, handler: EventHandler) -> None:
        self._subscribers[subscriber_id] = handler

    def unsubscribe(self, subscriber_id: str) -> None:
        self._subscribers.pop(subscriber_id, None)

    def publish_event(self, event: Event) -> None:
        for handler in list(self._subscribers.values()):
            try:
                handler(event)
            except Exception as exc:
                logger.error("event handler error: %s", exc)

    async def publish_event_async(self, event: Event) -> None:
        for handler in list(self._subscribers.values()):
            try:
                result = handler(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.error("async event handler error: %s", exc)

    def inbound_size(self) -> int:
        return self._inbound.qsize()

    def outbound_size(self) -> int:
        return self._outbound.qsize()


def new() -> MessageBus:
    return MessageBus()

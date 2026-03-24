"""Bus broadcast helpers."""
from pyclaw.bus.bus import MessageBus
from pyclaw.bus.types import Event, CACHE_KIND_AGENT


def broadcast_cache_invalidate(bus: MessageBus, kind: str, id: str = "") -> None:
    """Broadcast a cache invalidation event."""
    bus.publish_event(Event(name="cache.invalidate", payload={"kind": kind, "id": id}))


def broadcast_agent_updated(bus: MessageBus, agent_id: str) -> None:
    broadcast_cache_invalidate(bus, CACHE_KIND_AGENT, agent_id)

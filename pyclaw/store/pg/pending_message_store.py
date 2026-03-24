"""Pending message store — re-exports PGPendingMessageStore from pending_messages."""
from __future__ import annotations

from pyclaw.store.pg.pending_messages import PGPendingMessageStore

__all__ = ["PGPendingMessageStore"]

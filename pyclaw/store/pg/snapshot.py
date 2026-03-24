"""Snapshot store — re-exports PGUsageSnapshotStore from snapshots."""
from __future__ import annotations

from pyclaw.store.pg.snapshots import PGUsageSnapshotStore

__all__ = ["PGUsageSnapshotStore"]

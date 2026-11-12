"""Server-copy sync: bring a store up to date and measure how late each revision arrived."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from pv_memory.storage.backends import open_store
from pv_memory.storage.port import Store


@dataclass(frozen=True)
class Lag:
    revision: str
    made_at: float
    seen_at: float

    @property
    def seconds(self) -> float:
        return self.seen_at - self.made_at


def sync_once(store: Store, now: float | None = None) -> list[Lag]:
    arrivals = store.fetch()
    seen = time.time() if now is None else now
    return [Lag(a.revision, a.made_at, seen) for a in arrivals]


def sync_location(kind: str | None, location: str | Path, now: float | None = None) -> list[Lag]:
    """Sync any store, including episode and system stores, which hold no config to check."""
    return sync_once(open_store(kind, location), now)

"""Server-copy sync: bring a store up to date and measure how late each revision arrived."""
from __future__ import annotations

import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pv_memory.core import indexing
from pv_memory.core.preflight import open_checked
from pv_memory.core.recall import Memory
from pv_memory.storage import journal
from pv_memory.storage.backends import open_store
from pv_memory.storage.embedders import open_embedder
from pv_memory.storage.index import Index, default_location
from pv_memory.storage.journal import Journal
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


class Watch:
    """Stores held open across passes, so a backend that tracks changes in memory keeps its baseline,
    and the index they feed. Each store's part of the index is named after the last part of its location.

    Any store can be watched, including episode and system stores, which hold no config to check.
    """

    def __init__(self, kind: str | None, locations: Sequence[str | Path], index: Index | None = None):
        self.stores = [(str(location), open_store(kind, location)) for location in locations]
        self.index_location = default_location() if index is None else "(given)"
        self.index = index if index is not None else Index(self.index_location, open_embedder())

    def poll(self, now: float | None = None) -> list[tuple[str, Lag]]:
        return [(location, lag) for location, store in self.stores for lag in sync_once(store, now)]

    def update_index(self) -> list[tuple[str, indexing.Run]]:
        """Bring each store's part of the index up to date from its change feed."""
        return [(location, indexing.update(self.index, Path(location).name, store)) for location, store in self.stores]


CORE_STORE = "/data/stores/mem-core"


def core_location() -> str:
    """Where the server's core store is: PV_MEMORY_CORE_STORE, else the example compose file's path."""
    return os.environ.get("PV_MEMORY_CORE_STORE", CORE_STORE)


def serving(kind: str | None = None) -> Memory:
    """What the MCP server reads: the core store named by PV_MEMORY_CORE_STORE, the episodes store named by
    PV_MEMORY_EPISODES_STORE when set, and the index and journal in PV_MEMORY_DATA_DIR that the scheduler's
    watcher keeps current. The core store's part of the index is brought up to date once here, in case the
    watcher has not run yet. A store that fails its opening checks is refused."""
    location = core_location()
    store, name = open_checked(kind, location), Path(location).name
    index = Index(default_location(), open_embedder())
    indexing.update(index, name, store)
    episodes = os.environ.get("PV_MEMORY_EPISODES_STORE")
    return Memory(index, Journal(journal.default_location()), store=name,
                  episodes=open_store(kind, episodes) if episodes else None)


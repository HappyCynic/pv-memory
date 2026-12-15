# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Server-copy sync: bring a store up to date and measure how late each revision arrived."""
from __future__ import annotations

import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pv_memory.core import indexing, writes
from pv_memory.core.preflight import open_checked
from pv_memory.core.recall import Memory
from pv_memory.storage import journal
from pv_memory.storage.backends import open_store
from pv_memory.storage.canonicalizers import open_canonicalizer
from pv_memory.storage.embedders import open_embedder
from pv_memory.storage.index import Index, default_location
from pv_memory.storage.journal import Journal
from pv_memory.storage.port import Store
from pv_memory.storage.wal import Wal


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

    def __init__(self, kind: str | None, locations: Sequence[str | Path], index: Index | None = None,
                 wal: Wal | None = None):
        self.stores = [(str(location), open_store(kind, location)) for location in locations]
        self.index_location = default_location() if index is None else "(given)"
        self.index = index if index is not None else Index(self.index_location, open_embedder())
        self.wal = wal if wal is not None or index is not None else writes.open_wal()

    def poll(self, now: float | None = None) -> list[tuple[str, Lag]]:
        return [(location, lag) for location, store in self.stores for lag in sync_once(store, now)]

    def update_index(self) -> list[tuple[str, indexing.Run]]:
        """Bring each store's part of the index up to date from its change feed. After a rebuild, writes still in
        the write-ahead log are put back, so they stay visible until the flusher commits them."""
        runs = [(location, indexing.update(self.index, Path(location).name, store)) for location, store in self.stores]
        if any(run.rebuilt for _, run in runs):
            writes.reapply(self.index, self.wal)
        return runs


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
    wal = writes.open_wal()
    writes.reapply(index, wal)
    episodes = os.environ.get("PV_MEMORY_EPISODES_STORE")
    return Memory(index, Journal(journal.default_location()), store=name,
                  episodes=open_store(kind, episodes) if episodes else None, wal=wal,
                  episodes_store=Path(episodes).name if episodes else "mem-episodes",
                  canonicalizer=open_canonicalizer())


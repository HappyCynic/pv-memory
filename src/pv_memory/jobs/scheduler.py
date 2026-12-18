# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Scheduler sidecar: runs the background jobs listed in the design's Jobs section as phases land. Calls core.

Phase 2: the flusher every 15 seconds and the store watcher every 2 minutes, over the same open stores, index,
write-ahead log and journal, so the flusher is the one process that writes stores.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from pv_memory.core.flush import rebuild_journal
from pv_memory.core.recall import Memory
from pv_memory.core.sync import Watch
from pv_memory.jobs import flusher, watcher
from pv_memory.storage import journal
from pv_memory.storage.journal import Journal
from pv_memory.storage.system import SystemStore

log = logging.getLogger("pv_memory.scheduler")


def open_jobs(kind: str | None, locations: Sequence[str | Path]) -> tuple[Watch, Memory, SystemStore]:
    """The watcher's stores and index, and the memory the flusher reads its policies and log from. The first
    location is the core store."""
    watch = Watch(kind, locations)
    memory = Memory(watch.index, Journal(journal.default_location()), store=Path(locations[0]).name, wal=watch.wal)
    return watch, memory, SystemStore.from_settings()


def start(memory: Memory, system: SystemStore) -> None:
    """Before the first pass: reload the access journal from the system store when it is behind it (a new data
    volume, or an old copy of journal.sqlite), so recall ranks as it did."""
    rebuilt = rebuild_journal(memory.journal, system)
    if rebuilt is not None:
        log.info("access journal rebuilt from the system store: %d events, %d notes", rebuilt.events, rebuilt.notes)


def run(kind: str | None, locations: Sequence[str | Path], *, flush_every: float = flusher.POLL_SECONDS,
        watch_every: float = watcher.INTERVAL_SECONDS, once: bool = False) -> None:
    watch, memory, system = open_jobs(kind, locations)
    start(memory, system)
    stores = {Path(location).name: store for location, store in watch.stores}
    log.info("scheduler: flusher every %ds, watcher every %ds, over %s", flush_every, watch_every, ", ".join(stores))
    last_watch = float("-inf")
    while True:
        now = time.monotonic()
        try:
            if now - last_watch >= watch_every:
                watcher.poll(watch)
                last_watch = now
            flusher.tick(memory, stores, system)
        except Exception:
            log.exception("scheduler pass failed; retrying next interval")
        if once:
            return
        time.sleep(flush_every)

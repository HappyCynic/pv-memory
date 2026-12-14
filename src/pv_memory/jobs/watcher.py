# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Store watcher: every 2 minutes, bring each store up to date, log how late changes arrived, and index them.
Calls core."""
from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from pv_memory.core.sync import Lag, Watch

INTERVAL_SECONDS = 120
log = logging.getLogger("pv_memory.watcher")


def poll(watch_: Watch) -> list[Lag]:
    lags: list[Lag] = []
    for location, lag in watch_.poll():
        log.info("sync lag %.1fs for %s in %s", lag.seconds, lag.revision, location)
        lags.append(lag)
    for location, run in watch_.update_index():
        if run.rebuilt:
            log.info("indexed %d records in %s (full rebuild)", run.applied, location)
        elif run.applied:
            log.info("indexed %d changes in %s", run.applied, location)
        for skipped in run.skipped:
            log.warning("left %s out of the index in %s: %s (%s)", skipped.record_id, location, skipped.rule, skipped.detail)
    return lags


def run_once(kind: str | None, locations: Sequence[str | Path]) -> list[Lag]:
    """One pass over freshly opened stores. In git mode it reports new commits; files mode only sets a baseline."""
    return poll(Watch(kind, locations))


def watch(kind: str | None, locations: Sequence[str | Path], interval: float = INTERVAL_SECONDS) -> None:
    stores = Watch(kind, locations)
    for location, store in stores.stores:
        log.info("watching %s (%s, change feed %s) every %ds", location, store.kind,
                 store.capabilities()["change_feed"], interval)
    log.info("indexing into %s", stores.index_location)
    first = True
    while True:
        try:
            poll(stores)
            if first:
                log.info("first pass done; changes are logged as they arrive. Ctrl-C to stop")
                first = False
        except Exception:
            log.exception("watcher run failed; retrying next interval")
        time.sleep(interval)

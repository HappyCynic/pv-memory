"""Store watcher (Phase 0): fetch every 2 minutes and log commit-to-fetch lag. Calls core."""
from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from pathlib import Path

from pv_memory.core.sync import Lag, sync_location

INTERVAL_SECONDS = 120
log = logging.getLogger("pv_memory.watcher")


def run_once(kind: str | None, locations: Sequence[str | Path]) -> list[Lag]:
    lags: list[Lag] = []
    for location in locations:
        for lag in sync_location(kind, location):
            log.info("sync lag %.1fs for %s in %s", lag.seconds, lag.revision[:12], location)
            lags.append(lag)
    return lags


def watch(kind: str | None, locations: Sequence[str | Path], interval: float = INTERVAL_SECONDS) -> None:
    while True:
        try:
            run_once(kind, locations)
        except Exception:
            log.exception("watcher run failed; retrying next interval")
        time.sleep(interval)

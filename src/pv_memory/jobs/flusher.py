# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Flusher job: every 15 seconds, flush the write-ahead log to the stores when one is due. Calls core.

The scheduler runs it beside the watcher; it is the only process that writes stores (core/flush.py).
"""
from __future__ import annotations

import logging

from pv_memory.core import flush
from pv_memory.core.recall import Memory
from pv_memory.storage.port import Store
from pv_memory.storage.system import SystemStore

POLL_SECONDS = 15
log = logging.getLogger("pv_memory.flusher")


def tick(memory: Memory, stores: dict[str, Store], system: SystemStore) -> flush.Flushed | None:
    """One poll: flush if due, and log what happened."""
    done = flush.run_if_due(memory, stores, system)
    if done is None:
        return None
    for result in done.stores:
        if result.committed:
            log.info("flushed %d operations to %s (commit %s)", len(result.committed), result.store,
                     result.commit or "none: files mode")
        if result.held:
            log.warning("%d operations to %s wait for the user's verdict on a conflict", len(result.held), result.store)
        if result.stale:
            log.info("%s changed under %d records; retrying them next flush", result.store, len(result.stale))
        if result.refused:
            log.warning("refused a changeset for %s: %s", result.store, result.refused)
    return done

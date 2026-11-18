"""Storage: the access journal and context handles, in SQLite on the data volume.

The design keeps the access journal in mem-system, written by one flusher (Phase 2) that drains a SQLite
queue on the data volume. This is that SQLite side: every retrieval and every use signal is an event here.
Unlike the index it is not a cache, so it lives in its own file and survives an index rebuild.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  at REAL NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL, kind TEXT NOT NULL, client TEXT);
CREATE INDEX IF NOT EXISTS events_by_record ON events (store, record_id, kind);
CREATE TABLE IF NOT EXISTS handles (
  handle TEXT PRIMARY KEY, client TEXT NOT NULL, topic TEXT, minted_at REAL NOT NULL);
"""


def default_location() -> str:
    """journal.sqlite in PV_MEMORY_DATA_DIR, else memory only."""
    if data := os.environ.get("PV_MEMORY_DATA_DIR"):
        return str(Path(data) / "journal.sqlite")
    return ":memory:"


@dataclass(frozen=True)
class Handle:
    handle: str
    client: str
    topic: str | None
    minted_at: float


class Journal:
    def __init__(self, path: str | Path = ":memory:"):
        self.db = sqlite3.connect(str(path))
        self.db.executescript(_SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def record(self, store: str, record_ids: Iterable[str], kind: str, at: float, client: str | None = None) -> None:
        self.db.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?)",
                            [(at, store, record_id, kind, client) for record_id in record_ids])
        self.db.commit()

    def times(self, store: str, record_id: str, kinds: Iterable[str]) -> list[float]:
        """When each event of the given kinds happened to a record, most recent first."""
        kinds = list(kinds)
        marks = ", ".join("?" * len(kinds))
        rows = self.db.execute(f"SELECT at FROM events WHERE store = ? AND record_id = ? AND kind IN ({marks}) "
                               "ORDER BY at DESC", (store, record_id, *kinds))
        return [at for (at,) in rows]

    def mint(self, client: str, topic: str | None, at: float) -> Handle:
        handle = Handle("ctx-" + secrets.token_urlsafe(12), client, topic, at)
        self.db.execute("INSERT INTO handles VALUES (?, ?, ?, ?)", (handle.handle, client, topic, at))
        self.db.commit()
        return handle

    def handle(self, handle: str) -> Handle | None:
        row = self.db.execute("SELECT handle, client, topic, minted_at FROM handles WHERE handle = ?",
                              (handle,)).fetchone()
        return Handle(*row) if row else None

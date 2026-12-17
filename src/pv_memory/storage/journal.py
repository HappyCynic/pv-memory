# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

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
  at REAL NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL, kind TEXT NOT NULL, client TEXT,
  restored INTEGER NOT NULL DEFAULT 0, drained INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS events_by_record ON events (store, record_id, kind);
CREATE TABLE IF NOT EXISTS handles (
  handle TEXT PRIMARY KEY, client TEXT NOT NULL, topic TEXT, minted_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notes (
  at REAL NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL, kind TEXT NOT NULL, client TEXT, note TEXT NOT NULL,
  restored INTEGER NOT NULL DEFAULT 0, drained INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS checkpoints (
  task TEXT PRIMARY KEY, client TEXT NOT NULL, handle TEXT NOT NULL, state TEXT NOT NULL, saved_at REAL NOT NULL);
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
        # Shared on the data volume by the server and the scheduler: WAL and a busy timeout, as storage/wal.py does.
        self.db = sqlite3.connect(str(path), timeout=30.0)
        if str(path) != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)
        # A journal from before rebuilds gains per-row flags: `restored` (loaded from the system store) and `drained`
        # (copied to it). Rows up to its old rowid mark were drained already.
        for table, mark in (("events", "drained"), ("notes", "drained_notes")):
            columns = {row[1] for row in self.db.execute(f"PRAGMA table_info({table})")}
            if "restored" not in columns:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN restored INTEGER NOT NULL DEFAULT 0")
            if "drained" not in columns:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN drained INTEGER NOT NULL DEFAULT 0")
                self.db.execute(f"UPDATE {table} SET drained = 1 WHERE rowid <= ?", (self._meta(mark),))
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def record(self, store: str, record_ids: Iterable[str], kind: str, at: float, client: str | None = None) -> None:
        self.db.executemany("INSERT INTO events (at, store, record_id, kind, client) VALUES (?, ?, ?, ?, ?)",
                            [(at, store, record_id, kind, client) for record_id in record_ids])
        self.db.commit()

    def times(self, store: str, record_id: str, kinds: Iterable[str]) -> list[float]:
        """When each event of the given kinds happened to a record, most recent first."""
        kinds = list(kinds)
        marks = ", ".join("?" * len(kinds))
        rows = self.db.execute(f"SELECT at FROM events WHERE store = ? AND record_id = ? AND kind IN ({marks}) "
                               "ORDER BY at DESC", (store, record_id, *kinds))
        return [at for (at,) in rows]

    def note(self, store: str, record_ids: Iterable[str], kind: str, at: float, client: str | None, note: str) -> None:
        self.db.executemany("INSERT INTO notes (at, store, record_id, kind, client, note) VALUES (?, ?, ?, ?, ?, ?)",
                            [(at, store, rid, kind, client, note) for rid in record_ids])
        self.db.commit()

    def latest(self, store: str, kinds: Iterable[str]) -> dict[str, tuple[str, float, str | None]]:
        """Each record's most recent event of the given kinds: (kind, at, client)."""
        kinds = list(kinds)
        marks = ", ".join("?" * len(kinds))
        rows = self.db.execute(f"SELECT record_id, kind, at, client FROM events WHERE store = ? AND kind IN ({marks}) "
                               "ORDER BY at, rowid", (store, *kinds))
        return {rid: (kind, at, client) for rid, kind, at, client in rows}

    def notes_for(self, store: str, record_id: str) -> list[str]:
        rows = self.db.execute("SELECT note FROM notes WHERE store = ? AND record_id = ? ORDER BY at", (store, record_id))
        return [n for (n,) in rows]

    def save_checkpoint(self, task: str, client: str, handle: str, state: str, at: float) -> None:
        self.db.execute("INSERT OR REPLACE INTO checkpoints VALUES (?, ?, ?, ?, ?)", (task, client, handle, state, at))
        self.db.commit()

    def checkpoints(self, since: float, task: str | None = None) -> list[dict[str, object]]:
        """Checkpoints saved after `since` (the TTL's start), newest first; one task's when given."""
        sql = "SELECT task, client, state, saved_at FROM checkpoints WHERE saved_at > ?"
        args: list[object] = [since]
        if task is not None:
            sql += " AND task = ?"
            args.append(task)
        rows = self.db.execute(sql + " ORDER BY saved_at DESC", args)
        return [{"task": t, "client": c, "state": st, "saved_at": at} for t, c, st, at in rows]

    def expire_checkpoints(self, before: float) -> int:
        count = self.db.execute("DELETE FROM checkpoints WHERE saved_at <= ?", (before,)).rowcount
        self.db.commit()
        return int(count)

    def _meta(self, key: str) -> int:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return int(row[0]) if row else 0

    def _set_meta(self, key: str, value: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, str(value)))

    def undrained(self, limit: int = 10000) -> tuple[list[dict[str, object]], tuple[int, ...]]:
        """Events not yet copied to the system store's access journal, oldest first, and their row ids to mark.
        Rows restored from the system store came from it, so they are never drained again."""
        rows = self.db.execute("SELECT rowid, at, store, record_id, kind, client FROM events WHERE drained = 0 "
                               "AND restored = 0 ORDER BY rowid LIMIT ?", (limit,)).fetchall()
        events = [{"at": at, "store": store, "record_id": rid, "kind": kind, "client": client}
                  for _, at, store, rid, kind, client in rows]
        return events, tuple(row[0] for row in rows)

    def _mark(self, table: str, counter: str, rowids: Iterable[int]) -> None:
        ids = list(rowids)
        self.db.executemany(f"UPDATE {table} SET drained = 1 WHERE rowid = ?", [(i,) for i in ids])
        self._set_meta(counter, self._meta(counter) + len(ids))
        self.db.commit()

    def mark_drained(self, rowids: Iterable[int]) -> None:
        """These events are now in the system store, one line each."""
        self._mark("events", "system_events", rowids)

    def undrained_notes(self, limit: int = 10000) -> tuple[list[dict[str, object]], tuple[int, ...]]:
        """Feedback notes not yet copied to the system store, oldest first, and their row ids to mark."""
        rows = self.db.execute("SELECT rowid, at, store, record_id, kind, client, note FROM notes WHERE drained = 0 "
                               "AND restored = 0 ORDER BY rowid LIMIT ?", (limit,)).fetchall()
        notes = [{"at": at, "store": store, "record_id": rid, "kind": kind, "client": client, "note": note}
                 for _, at, store, rid, kind, client, note in rows]
        return notes, tuple(row[0] for row in rows)

    def mark_notes_drained(self, rowids: Iterable[int]) -> None:
        self._mark("notes", "system_notes", rowids)

    def system_counts(self) -> tuple[int, int]:
        """How many event and note lines this journal knows are in the system store."""
        return self._meta("system_events"), self._meta("system_notes")

    def restore(self, events: Iterable[dict[str, object]], notes: Iterable[dict[str, object]]) -> tuple[int, int]:
        """Replace everything already in the system store with its lines, in their order, marked restored. Rows not
        drained yet keep their place and still drain. Returns the numbers of events and notes restored."""
        events, notes = list(events), list(notes)
        with self.db:
            self.db.execute("DELETE FROM events WHERE restored = 1 OR drained = 1")
            self.db.execute("DELETE FROM notes WHERE restored = 1 OR drained = 1")
            self.db.executemany(
                "INSERT INTO events (at, store, record_id, kind, client, restored) VALUES (?, ?, ?, ?, ?, 1)",
                [(float(str(e["at"])), e["store"], e["record_id"], e["kind"], e.get("client")) for e in events])
            self.db.executemany(
                "INSERT INTO notes (at, store, record_id, kind, client, note, restored) VALUES (?, ?, ?, ?, ?, ?, 1)",
                [(float(str(n["at"])), n["store"], n["record_id"], n["kind"], n.get("client"), n["note"])
                 for n in notes])
            self._set_meta("system_events", len(events))
            self._set_meta("system_notes", len(notes))
        return len(events), len(notes)

    def mint(self, client: str, topic: str | None, at: float) -> Handle:
        handle = Handle("ctx-" + secrets.token_urlsafe(12), client, topic, at)
        self.db.execute("INSERT INTO handles VALUES (?, ?, ?, ?)", (handle.handle, client, topic, at))
        self.db.commit()
        return handle

    def handle(self, handle: str) -> Handle | None:
        row = self.db.execute("SELECT handle, client, topic, minted_at FROM handles WHERE handle = ?",
                              (handle,)).fetchone()
        return Handle(*row) if row else None

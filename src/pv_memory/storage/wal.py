# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Storage: the write-ahead log, wal.sqlite in PV_MEMORY_DATA_DIR.

One row per operation a write tool accepted: the op id and kind, the target store and record, the canonical
record (or field edits) and the base it was made against, who made it and under which scope, its Refs, and its
status. Like the journal it is not a cache: it lives in its own file and survives an index rebuild, and core
re-applies pending and held operations to the index after one. The MCP server and the flusher both open it on
the same data volume; SQLite's WAL journal mode with a busy timeout keeps them apart, and only the flusher moves
an operation past `pending` or `held`.

The log stores what core gives it and decides nothing.
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PENDING, HELD, COMMITTED, REFUSED, DROPPED = "pending", "held", "committed", "refused", "dropped"
OPEN = (PENDING, HELD)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ops (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, op_id TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, store TEXT NOT NULL,
  record_id TEXT NOT NULL, record TEXT NOT NULL, fields TEXT, base_rev TEXT, base_record TEXT,
  client TEXT NOT NULL, scope TEXT NOT NULL, refs TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL,
  updated_at REAL NOT NULL, note TEXT);
CREATE INDEX IF NOT EXISTS ops_by_status ON ops (status, seq);
CREATE INDEX IF NOT EXISTS ops_by_record ON ops (store, record_id, status);
CREATE TABLE IF NOT EXISTS conflicts (
  conflict_id TEXT PRIMARY KEY, op_id TEXT NOT NULL, store TEXT NOT NULL, record_id TEXT NOT NULL,
  field TEXT NOT NULL, base TEXT, user TEXT, ours TEXT, status TEXT NOT NULL, created_at REAL NOT NULL,
  verdict TEXT, settled_at REAL);
CREATE TABLE IF NOT EXISTS proposals (
  proposal_id TEXT PRIMARY KEY, body TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL,
  closed_at REAL);
CREATE TABLE IF NOT EXISTS receipts (
  client TEXT NOT NULL, tool TEXT NOT NULL, client_ref TEXT NOT NULL, receipt TEXT NOT NULL, created_at REAL NOT NULL,
  PRIMARY KEY (client, tool, client_ref));
"""


def default_location() -> str:
    """wal.sqlite in PV_MEMORY_DATA_DIR, else memory only."""
    if data := os.environ.get("PV_MEMORY_DATA_DIR"):
        return str(Path(data) / "wal.sqlite")
    return ":memory:"


@dataclass(frozen=True)
class Op:
    op_id: str
    kind: str  # remember, supersede, episode, pin_request, verdict, ...
    store: str
    record_id: str
    record: dict[str, Any]  # the record as it will be after the operation
    client: str
    scope: str
    refs: tuple[str, ...]
    status: str = PENDING
    created_at: float = 0.0
    fields: tuple[str, ...] | None = None  # the fields an edit changes; None for a new record
    base_rev: str | None = None
    base_record: dict[str, Any] | None = None
    note: str | None = None
    seq: int = 0
    updated_at: float = field(default=0.0, compare=False)


@dataclass(frozen=True)
class Conflict:
    """A field both the user and a pending operation changed, to different values. `base`, `user` and `ours`
    are the field's values in the operation's base record, in the store now, and in the operation."""

    conflict_id: str
    op_id: str
    store: str
    record_id: str
    field: str
    base: Any
    user: Any
    ours: Any
    status: str  # open or settled
    created_at: float
    verdict: str | None = None


def _op(row: Sequence[Any]) -> Op:
    (seq, op_id, kind, store, record_id, record, fields, base_rev, base_record, client, scope, refs, status, created,
     updated, note) = row
    return Op(op_id, kind, store, record_id, json.loads(record), client, scope, tuple(json.loads(refs)), status,
              created, tuple(json.loads(fields)) if fields is not None else None, base_rev,
              json.loads(base_record) if base_record is not None else None, note, seq, updated)


_COLUMNS = ("seq, op_id, kind, store, record_id, record, fields, base_rev, base_record, client, scope, refs, status, "
            "created_at, updated_at, note")


class Wal:
    def __init__(self, path: str | Path = ":memory:"):
        self.db = sqlite3.connect(str(path), timeout=30.0, isolation_level=None)
        if str(path) != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(_SCHEMA)

    def close(self) -> None:
        self.db.close()

    def append(self, ops: Iterable[Op], receipt: tuple[str, str, str, Mapping[str, Any]] | None = None,
               at: float = 0.0) -> None:
        """Log operations, and the call's receipt under its client reference, in one transaction."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for op in ops:
                self.db.execute(
                    f"INSERT INTO ops ({_COLUMNS}) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (op.op_id, op.kind, op.store, op.record_id, json.dumps(op.record, sort_keys=True, default=str),
                     json.dumps(list(op.fields)) if op.fields is not None else None, op.base_rev,
                     json.dumps(op.base_record, sort_keys=True, default=str) if op.base_record is not None else None,
                     op.client, op.scope, json.dumps(list(op.refs)), op.status, op.created_at or at,
                     op.created_at or at, op.note))
            if receipt is not None:
                client, tool, client_ref, body = receipt
                self.db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?, ?)",
                                (client, tool, client_ref, json.dumps(body, sort_keys=True, default=str), at))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def receipt(self, client: str, tool: str, client_ref: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT receipt FROM receipts WHERE client = ? AND tool = ? AND client_ref = ?",
                              (client, tool, client_ref)).fetchone()
        return json.loads(row[0]) if row else None

    def ops(self, statuses: Sequence[str] = OPEN, store: str | None = None) -> list[Op]:
        """Operations with the given statuses, oldest first."""
        marks = ", ".join("?" * len(statuses))
        sql = f"SELECT {_COLUMNS} FROM ops WHERE status IN ({marks})"
        args: list[Any] = list(statuses)
        if store is not None:
            sql += " AND store = ?"
            args.append(store)
        return [_op(r) for r in self.db.execute(sql + " ORDER BY seq", args)]

    def op(self, op_id: str) -> Op | None:
        row = self.db.execute(f"SELECT {_COLUMNS} FROM ops WHERE op_id = ?", (op_id,)).fetchone()
        return _op(row) if row else None

    def for_record(self, store: str, record_id: str, statuses: Sequence[str] = OPEN) -> list[Op]:
        marks = ", ".join("?" * len(statuses))
        rows = self.db.execute(f"SELECT {_COLUMNS} FROM ops WHERE store = ? AND record_id = ? AND status IN ({marks}) "
                               "ORDER BY seq", (store, record_id, *statuses))
        return [_op(r) for r in rows]

    def set_status(self, op_ids: Iterable[str], status: str, at: float, note: str | None = None) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        self.db.executemany("UPDATE ops SET status = ?, updated_at = ?, note = COALESCE(?, note) WHERE op_id = ?",
                            [(status, at, note, op_id) for op_id in op_ids])
        self.db.execute("COMMIT")

    def oldest_open(self) -> float | None:
        """When the oldest pending operation was logged, or None."""
        row = self.db.execute("SELECT MIN(created_at) FROM ops WHERE status = ?", (PENDING,)).fetchone()
        return row[0] if row and row[0] is not None else None

    def add_conflicts(self, conflicts: Iterable[Conflict]) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        self.db.executemany(
            "INSERT OR IGNORE INTO conflicts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)",
            [(c.conflict_id, c.op_id, c.store, c.record_id, c.field, json.dumps(c.base, default=str),
              json.dumps(c.user, default=str), json.dumps(c.ours, default=str), c.status, c.created_at)
             for c in conflicts])
        self.db.execute("COMMIT")

    def conflicts(self, status: str | None = "open") -> list[Conflict]:
        sql = "SELECT conflict_id, op_id, store, record_id, field, base, user, ours, status, created_at, verdict " \
              "FROM conflicts"
        rows = self.db.execute(sql + (" WHERE status = ?" if status else "") + " ORDER BY created_at, conflict_id",
                               (status,) if status else ())
        return [Conflict(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]), json.loads(r[6]), json.loads(r[7]), r[8],
                         r[9], r[10]) for r in rows]

    def settle(self, conflict_id: str, verdict: str, at: float) -> None:
        self.db.execute("UPDATE conflicts SET status = 'settled', verdict = ?, settled_at = ? WHERE conflict_id = ?",
                        (verdict, at, conflict_id))

    def add_proposal(self, proposal: Mapping[str, Any], at: float) -> None:
        """A configuration proposal waiting for the user's verdict (add-onboarding)."""
        self.db.execute("INSERT INTO proposals VALUES (?, ?, 'pending', ?, NULL)",
                        (proposal["id"], json.dumps(proposal, sort_keys=True, default=str), at))

    def proposal(self, proposal_id: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT body, status FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
        return {**json.loads(row[0]), "status": row[1]} if row else None

    def proposals(self, status: str = "pending") -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT body, status FROM proposals WHERE status = ? ORDER BY created_at, proposal_id",
                               (status,))
        return [{**json.loads(body), "status": s} for body, s in rows]

    def close_proposal(self, proposal_id: str, status: str, at: float) -> None:
        self.db.execute("UPDATE proposals SET status = ?, closed_at = ? WHERE proposal_id = ?",
                        (status, at, proposal_id))

    def count(self, status: str = PENDING) -> int:
        return int(self.db.execute("SELECT COUNT(*) FROM ops WHERE status = ?", (status,)).fetchone()[0])

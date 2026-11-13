"""Storage: the search index, a SQLite cache of canonical records (FTS5 plus a sqlite-vec column).

The index stores what core gives it and decides nothing: core chooses which records go in, their
search text and their edges. Its only inputs are canonical records and revisions from the port, so
it holds no backend paths and can be deleted and rebuilt at any time.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import struct
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import sqlite_vec  # type: ignore[import-untyped]


def default_location() -> str:
    """Where the index lives: PV_MEMORY_INDEX, else index.sqlite in PV_MEMORY_DATA_DIR, else memory only."""
    if path := os.environ.get("PV_MEMORY_INDEX"):
        return path
    if data := os.environ.get("PV_MEMORY_DATA_DIR"):
        return str(Path(data) / "index.sqlite")
    return ":memory:"


class Embedder(Protocol):
    """Turns search text into vectors. ADR-004 picks the real model; tests use FakeEmbedder."""

    dim: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class FakeEmbedder:
    """A deterministic stand-in: the same text always gives the same unit vector."""

    def __init__(self, dim: int = 8):
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            raw = [b - 127.5 for b in digest[: self.dim]]
            norm = sum(x * x for x in raw) ** 0.5 or 1.0
            vectors.append([x / norm for x in raw])
        return vectors


@dataclass(frozen=True)
class IndexItem:
    """One record as the index holds it."""

    record_id: str
    record_type: str
    revision: str
    valid_from: str | None
    valid_to: str | None
    text: str
    record: dict[str, Any]
    edges: tuple[tuple[str, str], ...]  # (field, target record id)


@dataclass(frozen=True)
class Indexed:
    """A record read back from the index, with who made the change that put it there."""

    item: IndexItem
    authored_by: str


_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
  store TEXT NOT NULL, record_id TEXT NOT NULL, record_type TEXT NOT NULL, revision TEXT NOT NULL,
  valid_from TEXT, valid_to TEXT, text TEXT NOT NULL, record TEXT NOT NULL, authored_by TEXT NOT NULL,
  PRIMARY KEY (store, record_id));
CREATE TABLE IF NOT EXISTS edges (
  store TEXT NOT NULL, source TEXT NOT NULL, field TEXT NOT NULL, target TEXT NOT NULL,
  PRIMARY KEY (store, source, field, target));
CREATE TABLE IF NOT EXISTS cursors (store TEXT PRIMARY KEY, cursor TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(store UNINDEXED, record_id UNINDEXED, text);
"""


class Index:
    def __init__(self, path: str | Path = ":memory:", embedder: Embedder | None = None):
        self.embedder = embedder
        self.db = sqlite3.connect(str(path))
        self.db.enable_load_extension(True)
        sqlite_vec.load(self.db)
        self.db.enable_load_extension(False)
        self.db.executescript(_SCHEMA)
        if embedder is not None:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS vectors USING vec0("
                            f"key TEXT PRIMARY KEY, embedding float[{embedder.dim}])")
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def put(self, store: str, item: IndexItem, authored_by: str) -> None:
        self._delete(store, item.record_id)
        self.db.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (store, item.record_id, item.record_type, item.revision, item.valid_from, item.valid_to,
                         item.text, json.dumps(item.record, sort_keys=True, default=str), authored_by))
        self.db.executemany("INSERT OR IGNORE INTO edges VALUES (?, ?, ?, ?)",
                            [(store, item.record_id, f, target) for f, target in item.edges])
        self.db.execute("INSERT INTO search VALUES (?, ?, ?)", (store, item.record_id, item.text))
        if self.embedder is not None:
            (vector,) = self.embedder.embed([item.text])
            self.db.execute("INSERT INTO vectors VALUES (?, ?)",
                            (f"{store}\0{item.record_id}", struct.pack(f"{len(vector)}f", *vector)))
        self.db.commit()

    def remove(self, store: str, record_id: str) -> None:
        self._delete(store, record_id)
        self.db.commit()

    def clear(self, store: str) -> None:
        for (record_id,) in self.db.execute("SELECT record_id FROM records WHERE store = ?", (store,)).fetchall():
            self._delete(store, record_id)
        self.db.execute("DELETE FROM cursors WHERE store = ?", (store,))
        self.db.commit()

    def _delete(self, store: str, record_id: str) -> None:
        for table, column in (("records", "record_id"), ("edges", "source"), ("search", "record_id")):
            self.db.execute(f"DELETE FROM {table} WHERE store = ? AND {column} = ?", (store, record_id))
        if self.embedder is not None:
            self.db.execute("DELETE FROM vectors WHERE key = ?", (f"{store}\0{record_id}",))

    def cursor(self, store: str) -> str | None:
        row = self.db.execute("SELECT cursor FROM cursors WHERE store = ?", (store,)).fetchone()
        return row[0] if row else None

    def set_cursor(self, store: str, cursor: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO cursors VALUES (?, ?)", (store, cursor))
        self.db.commit()

    def get(self, store: str, record_id: str) -> Indexed | None:
        row = self.db.execute("SELECT record_id, record_type, revision, valid_from, valid_to, text, record, authored_by "
                              "FROM records WHERE store = ? AND record_id = ?", (store, record_id)).fetchone()
        if row is None:
            return None
        edges = self.db.execute("SELECT field, target FROM edges WHERE store = ? AND source = ? ORDER BY field, target",
                                (store, record_id)).fetchall()
        item = IndexItem(row[0], row[1], row[2], row[3], row[4], row[5], json.loads(row[6]),
                         tuple((f, t) for f, t in edges))
        return Indexed(item, row[7])

    def items(self, store: str) -> Iterator[Indexed]:
        ids = [r for (r,) in self.db.execute("SELECT record_id FROM records WHERE store = ? ORDER BY record_id", (store,))]
        for record_id in ids:
            indexed = self.get(store, record_id)
            if indexed is not None:
                yield indexed

    def match(self, store: str, query: str, limit: int = 10) -> list[str]:
        """Record ids whose text matches an FTS5 query, best first."""
        rows = self.db.execute("SELECT record_id FROM search WHERE store = ? AND search MATCH ? ORDER BY rank LIMIT ?",
                               (store, query, limit))
        return [r for (r,) in rows]

    def nearest(self, store: str, text: str, limit: int = 10) -> list[str]:
        """Record ids nearest to `text` by embedding. Empty without an embedder."""
        if self.embedder is None:
            return []
        (vector,) = self.embedder.embed([text])
        rows = self.db.execute("SELECT key FROM vectors WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                               (struct.pack(f"{len(vector)}f", *vector), limit * 4)).fetchall()
        prefix = f"{store}\0"
        return [key[len(prefix):] for (key,) in rows if key.startswith(prefix)][:limit]

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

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
    """Turns search text into unit vectors: statements as documents, questions as queries, each with the prefix its
    model expects. `storage.embedders.open_embedder` picks one; tests use FakeEmbedder."""

    name: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FakeEmbedder:
    """A deterministic stand-in: the same text always gives the same unit vector. A different `salt` stands for a
    different model."""

    def __init__(self, dim: int = 8, salt: str = ""):
        self.dim = dim
        self.salt = salt
        self.name = f"fake{salt}"

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            digest = hashlib.sha256((self.salt + text).encode("utf-8")).digest()
            raw = [b - 127.5 for b in digest[: self.dim]]
            norm = sum(x * x for x in raw) ** 0.5 or 1.0
            vectors.append([x / norm for x in raw])
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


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
    keys: str = ""  # extra searchable words (subject, predicate); searched, not read back


@dataclass(frozen=True)
class Indexed:
    """A record read back from the index, with who made the change that put it there."""

    item: IndexItem
    authored_by: str


# Bumped whenever the tables change; an index with another version is dropped and rebuilt from the stores.
SCHEMA_VERSION = 3
_TABLES = ("records", "edges", "cursors", "configs", "meta", "search", "vectors")
_EMBED_BATCH = 64
_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
  store TEXT NOT NULL, record_id TEXT NOT NULL, record_type TEXT NOT NULL, revision TEXT NOT NULL,
  valid_from TEXT, valid_to TEXT, text TEXT NOT NULL, record TEXT NOT NULL, authored_by TEXT NOT NULL,
  PRIMARY KEY (store, record_id));
CREATE TABLE IF NOT EXISTS edges (
  store TEXT NOT NULL, source TEXT NOT NULL, field TEXT NOT NULL, target TEXT NOT NULL,
  PRIMARY KEY (store, source, field, target));
CREATE TABLE IF NOT EXISTS cursors (store TEXT PRIMARY KEY, cursor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS configs (store TEXT NOT NULL, name TEXT NOT NULL, config TEXT NOT NULL,
  PRIMARY KEY (store, name));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(store UNINDEXED, record_id UNINDEXED, text, keys,
  tokenize = 'porter unicode61');
"""


class Index:
    def __init__(self, path: str | Path = ":memory:", embedder: Embedder | None = None):
        self.embedder = embedder
        # Shared on the data volume by the server and the scheduler: WAL so the flusher's writes never lock the
        # server's reads out, and a busy timeout for the rare writer-writer overlap (as storage/wal.py does).
        self.db = sqlite3.connect(str(path), timeout=30.0)
        if str(path) != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.enable_load_extension(True)
        sqlite_vec.load(self.db)
        self.db.enable_load_extension(False)
        if self.db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            for table in _TABLES:
                self.db.execute(f"DROP TABLE IF EXISTS {table}")
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.db.executescript(_SCHEMA)
        # Vectors from two models are never compared: a different embedder (or none) drops them all.
        built = self.db.execute("SELECT value FROM meta WHERE key = 'embedder'").fetchone()
        wanted = f"{embedder.name} dim={embedder.dim}" if embedder is not None else None
        changed = (built[0] if built else None) != wanted
        if changed:
            self.db.execute("DROP TABLE IF EXISTS vectors")
            self.db.execute("DELETE FROM meta WHERE key = 'embedder'")
        if embedder is not None:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS vectors USING vec0("
                            f"key TEXT PRIMARY KEY, embedding float[{embedder.dim}])")
            if changed:
                self._embed_all()
                self.db.execute("INSERT INTO meta VALUES ('embedder', ?)", (wanted,))
        self.db.commit()

    def _embed_all(self) -> None:
        """Embed every record already in the index with the current embedder."""
        assert self.embedder is not None
        rows = self.db.execute("SELECT store, record_id, text FROM records ORDER BY store, record_id").fetchall()
        for start in range(0, len(rows), _EMBED_BATCH):
            batch = rows[start:start + _EMBED_BATCH]
            vectors = self.embedder.embed_documents([text for _, _, text in batch])
            self.db.executemany("INSERT INTO vectors VALUES (?, ?)",
                                [(f"{store}\0{record_id}", struct.pack(f"{len(v)}f", *v))
                                 for (store, record_id, _), v in zip(batch, vectors, strict=True)])

    def close(self) -> None:
        self.db.close()

    def put(self, store: str, item: IndexItem, authored_by: str) -> None:
        self._delete(store, item.record_id)
        self.db.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (store, item.record_id, item.record_type, item.revision, item.valid_from, item.valid_to,
                         item.text, json.dumps(item.record, sort_keys=True, default=str), authored_by))
        self.db.executemany("INSERT OR IGNORE INTO edges VALUES (?, ?, ?, ?)",
                            [(store, item.record_id, f, target) for f, target in item.edges])
        self.db.execute("INSERT INTO search VALUES (?, ?, ?, ?)", (store, item.record_id, item.text, item.keys))
        if self.embedder is not None:
            (vector,) = self.embedder.embed_documents([item.text])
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
        self.db.execute("DELETE FROM configs WHERE store = ?", (store,))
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

    def put_config(self, store: str, name: str, config: dict[str, Any]) -> None:
        # The config's own key order is kept: it is the order the user wrote, and generated text follows it.
        self.db.execute("INSERT OR REPLACE INTO configs VALUES (?, ?, ?)",
                        (store, name, json.dumps(config, default=str)))
        self.db.commit()

    def config(self, store: str, name: str) -> dict[str, Any] | None:
        """The last valid copy of a store's named config, as the change feed delivered it."""
        row = self.db.execute("SELECT config FROM configs WHERE store = ? AND name = ?", (store, name)).fetchone()
        return json.loads(row[0]) if row else None

    def rows(self, store: str) -> list[Indexed]:
        """Every record of a store in one read, edges included."""
        edges: dict[str, list[tuple[str, str]]] = {}
        for source, f, target in self.db.execute(
                "SELECT source, field, target FROM edges WHERE store = ? ORDER BY field, target", (store,)):
            edges.setdefault(source, []).append((f, target))
        rows = self.db.execute("SELECT record_id, record_type, revision, valid_from, valid_to, text, record, authored_by "
                               "FROM records WHERE store = ? ORDER BY record_id", (store,))
        return [Indexed(IndexItem(r[0], r[1], r[2], r[3], r[4], r[5], json.loads(r[6]), tuple(edges.get(r[0], ()))),
                        r[7]) for r in rows]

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
        """Record ids whose text or keys match an FTS5 query, best first (BM25)."""
        rows = self.db.execute("SELECT record_id FROM search WHERE store = ? AND search MATCH ? ORDER BY rank LIMIT ?",
                               (store, query, limit))
        return [r for (r,) in rows]

    def nearest(self, store: str, text: str, limit: int = 10) -> list[str]:
        """Record ids nearest to `text` by embedding. Empty without an embedder."""
        return [record_id for record_id, _ in self.nearest_scored(store, text, limit)]

    def nearest_scored(self, store: str, text: str, limit: int = 10) -> list[tuple[str, float]]:
        """(record id, cosine similarity) nearest to `text`, best first. Empty without an embedder."""
        if self.embedder is None:
            return []
        vector = self.embedder.embed_query(text)
        rows = self.db.execute("SELECT key, distance FROM vectors WHERE embedding MATCH ? AND k = ? ORDER BY distance",
                               (struct.pack(f"{len(vector)}f", *vector), limit * 4)).fetchall()
        prefix = f"{store}\0"
        # Vectors are unit length, so L2 distance d gives cosine 1 - d^2 / 2.
        return [(key[len(prefix):], 1 - distance * distance / 2) for key, distance in rows
                if key.startswith(prefix)][:limit]

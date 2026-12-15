# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""What goes into the search index, and keeping it current from each store's change feed.

The index is a cache of canonical records from the port. Records that fail the required-field rule or
hold a secret are left out and reported; secret findings name the record and the kind, never the value.
It also caches each store's valid configs, so a process that reads the index sees a config edit as soon as
the watcher indexes it, without a restart.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pv_memory.core import records
from pv_memory.storage.index import Index, IndexItem
from pv_memory.storage.port import ConfigMissing, CursorExpired, Store, record_id_of, record_type_of

# Text fields searched, in order; the body comes last.
_TEXT_FIELDS = ("statement", "value", "name", "description", "body")
# Fields whose words are searchable but are not shown: who a claim is about and what it says of them.
_KEY_FIELDS = ("subject", "predicate", "domain", "label")


@dataclass(frozen=True)
class Skipped:
    """A record left out of the index, and why. Never carries a secret's value."""

    store: str
    record_id: str
    rule: str  # missing_fields, secret or config_invalid
    detail: str


@dataclass(frozen=True)
class Run:
    """One pass over a store: how many records it wrote or removed, what it left out, and whether it rebuilt."""

    applied: int
    skipped: list[Skipped]
    rebuilt: bool


def _date(value: Any) -> str | None:
    return None if value in (None, "") else str(value)


def index_item(record: Mapping[str, Any], revision: str) -> IndexItem | None:
    """The index's form of a canonical record, or None for an item that is not a record (a note, a README)."""
    record_id, record_type = record_id_of(record), record_type_of(record)
    if not isinstance(record_id, str) or record_type not in records.RECORD_DEFS:
        return None
    edges = []
    for name in sorted(records.link_fields(record_type)):
        value = record.get(name)
        for target in value if isinstance(value, list) else [value]:
            if isinstance(target, str) and target:
                edges.append((name, target))
    text = "\n".join(str(record[f]) for f in _TEXT_FIELDS if record.get(f) not in (None, ""))
    return IndexItem(record_id, record_type, revision, _date(record.get("valid_from")), _date(record.get("valid_to")),
                     text, dict(record), tuple(edges), keys_of(record))


def keys_of(record: Mapping[str, Any]) -> str:
    """Searchable words that are not shown: the subject, predicate, domain and label, split at _ and -."""
    return " ".join(str(record[f]).replace("_", " ").replace("-", " ") for f in _KEY_FIELDS if record.get(f))


def _refusal(store: str, record: Mapping[str, Any]) -> Skipped | None:
    record_id = str(record_id_of(record))
    if missing := records.missing_fields(record):
        return Skipped(store, record_id, "missing_fields", ", ".join(missing))
    if kinds := records.secret_kinds(record):
        return Skipped(store, record_id, "secret", ", ".join(kinds))
    return None


def index_record(index: Index, store: str, record: Mapping[str, Any], revision: str,
                 authored_by: str) -> Skipped | None:
    """Put one record in the index under core's rules, or remove it and say why it was left out."""
    return _put(index, store, record, revision, authored_by)


def _put(index: Index, store: str, record: Mapping[str, Any], revision: str, authored_by: str) -> Skipped | None:
    item = index_item(record, revision)
    if item is None:
        return None
    if skipped := _refusal(store, record):
        index.remove(store, item.record_id)
        return skipped
    index.put(store, item, authored_by)
    return None


def _configs(index: Index, name: str, store: Store, names: list[str]) -> list[Skipped]:
    """Cache each named config that is present and valid; an invalid one keeps the last good copy."""
    skipped = []
    for config_name in names:
        if config_name not in records.CONFIG_NAMES:
            continue
        try:
            config = store.read_config(config_name)
        except ConfigMissing:
            continue
        if problems := records.config_problems(config_name, config):
            path, message = problems[0]
            skipped.append(Skipped(name, f"config:{config_name}", "config_invalid", f"{path}: {message}"))
        else:
            index.put_config(name, config_name, config)
    return skipped


def rebuild(index: Index, name: str, store: Store) -> Run:
    """Drop a store's part of the index and rebuild it from a full read through the port.

    The cursor is taken before the read, so a change made during the rebuild is read again next time.
    """
    cursor = store.changes(None).cursor
    index.clear(name)
    skipped = _configs(index, name, store, list(records.CONFIG_NAMES))
    for entry in store.entries():
        if entry.record is not None and entry.revision is not None and (
                found := _put(index, name, entry.record, entry.revision, "rebuild")):
            skipped.append(found)
    index.set_cursor(name, cursor)
    return Run(sum(1 for _ in index.items(name)), skipped, rebuilt=True)


def update(index: Index, name: str, store: Store) -> Run:
    """Apply the store's changes since the index's cursor, as user-authored edits.

    With no cursor yet, or one the store can no longer read from, rebuild instead.
    """
    cursor = index.cursor(name)
    if cursor is None:
        return rebuild(index, name, store)
    try:
        feed = store.changes(cursor)
    except CursorExpired:
        return rebuild(index, name, store)
    skipped = _configs(index, name, store, feed.configs)
    for change in feed.changes:
        if change.record is None or change.revision is None:
            index.remove(name, change.record_id)
        elif found := _put(index, name, change.record, change.revision, "user"):
            skipped.append(found)
    index.set_cursor(name, feed.cursor)
    return Run(len(feed.changes) + len(feed.configs) - len(skipped), skipped, rebuilt=False)

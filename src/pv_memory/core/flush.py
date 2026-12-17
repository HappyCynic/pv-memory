# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The flush: carry the write-ahead log to the stores, one attributed changeset per store (design: Write path, 6).

Called only by the flusher job in the scheduler, the one process that writes stores (an architecture test keeps
the server and the watcher from reaching it). For each store with pending operations it brings the store up to
date, compares every pending field edit three ways (core/conflicts.py), builds one changeset with a message and
trailers, applies it through the port, appends the changeset ledger and access journal in the system store, adds
the day's activity lines to the core store, and marks the operations committed. A store that refuses a changeset
keeps its operations pending for the next flush; a changeset without Refs is refused before it reaches the port.
"""
from __future__ import annotations

import logging
import os
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pv_memory.core import conflicts, indexing, recall, records
from pv_memory.core.rules import Check
from pv_memory.storage.index import Index
from pv_memory.storage.journal import Journal
from pv_memory.storage.port import Append, Applied, Changeset, ConfigWrite, Create, Edit, RecordNotFound, Store
from pv_memory.storage.system import SystemStore
from pv_memory.storage.wal import HELD, PENDING, Conflict, Op, Wal

log = logging.getLogger("pv_memory.flush")
DEFAULT_INTERVAL_MINUTES, DEFAULT_MAX_OPS = 5, 20
COMMITTED_BY = "pv-memory"


def thresholds(policies: Mapping[str, Any]) -> tuple[float, int]:
    """(seconds, operations) from the policies' committer settings, with the design's defaults."""
    committer = policies.get("committer") or {}
    minutes = committer.get("interval_minutes") or DEFAULT_INTERVAL_MINUTES
    return float(minutes) * 60.0, int(committer.get("max_ops") or DEFAULT_MAX_OPS)


def due(wal: Wal, policies: Mapping[str, Any], now: float) -> bool:
    """A flush is due when the oldest pending operation is the interval old, or max_ops operations are pending."""
    seconds, max_ops = thresholds(policies)
    oldest = wal.oldest_open()
    return oldest is not None and (wal.count(PENDING) >= max_ops or now - oldest >= seconds)


def on_behalf_of() -> str:
    return os.environ.get("PV_MEMORY_ON_BEHALF_OF", "the user")


@dataclass
class StoreResult:
    store: str
    committed: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)  # record ids the store reported stale: retried next flush
    held: list[str] = field(default_factory=list)  # op ids waiting for the user (conflicts)
    refused: str | None = None  # a check that refused the whole changeset (refs_missing)
    commit: str | None = None
    ledger_commit: str | None = None


@dataclass
class Flushed:
    stores: list[StoreResult]
    views: list[str] = field(default_factory=list)  # dashboards installed in the core store by this flush

    def committed(self) -> list[str]:
        return [op for s in self.stores for op in s.committed]


def summary(ops: Sequence[Op]) -> str:
    kinds = Counter(op.kind for op in ops)
    clients = sorted({op.client for op in ops})
    detail = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items()))
    return f"pv-memory: {len(ops)} op{'s' if len(ops) != 1 else ''} ({detail}) from {', '.join(clients)}"


def trailers(ops: Sequence[Op]) -> tuple[tuple[str, str], ...]:
    def joined(values: Sequence[str]) -> str:
        return ", ".join(dict.fromkeys(values))

    out = [("Op-Ids", joined([op.op_id for op in ops]))]
    superseded = [op.record_id for op in ops if op.kind == "supersede"]
    if superseded:
        out.append(("Superseded", joined(superseded)))
    out += [("Refs", joined([r for op in ops for r in op.refs])), ("On-Behalf-Of", on_behalf_of()),
            ("Client", joined([op.client for op in ops])), ("Scope", joined([op.scope for op in ops]))]
    return tuple(out)


def _activity(ops: Sequence[Op], now: datetime) -> Append:
    entries = [{"op_id": op.op_id, "time": datetime.fromtimestamp(op.created_at, UTC).strftime("%H:%M"),
                "client": op.client, "kind": op.kind, "record_id": op.record_id,
                "statement": op.record.get("statement") or op.record.get("summary") or _config_line(op)}
               for op in ops]
    return Append({"type": "activity", "date": now.date().isoformat()}, {"op_id": ops[0].op_id, "lines": entries})


def _config_line(op: Op) -> str | None:
    if op.kind != "config":
        return None
    return (f"{op.record['config']} config changed by proposal {op.record.get('proposal')} from "
            f"{op.record.get('proposed_by')}, approved through {op.record.get('approved_by')}")


class _Plan:
    """The changeset for one store, built from its pending operations."""

    def __init__(self) -> None:
        self.creates: dict[str, dict[str, Any]] = {}
        self.edits: dict[str, tuple[dict[str, Any], str]] = {}
        self.appends: list[Append] = []
        self.configs: dict[str, dict[str, Any]] = {}
        self.ops: list[Op] = []
        self.conflicts: list[Conflict] = []
        self.held: list[str] = []


def _plan(store: Store, ops: Sequence[Op], at: float) -> _Plan:
    plan = _Plan()
    for op in ops:
        if op.kind == "episode":
            plan.appends.append(Append(op.record.get("log") or {}, op.record.get("entry") or {}))
            plan.ops.append(op)
            continue
        if op.kind == "config":  # a configuration change, compared leaf by leaf with the config as it is now
            name = str(op.record["config"])
            current = plan.configs.get(name) or store.read_config(name)
            merged, clashes = conflicts.compare_config(op.base_record or {}, op.record["data"], current)
            if not clashes and (problems := records.config_problems(name, merged)):
                path, message = problems[0]  # never write a config the store would refuse to open
                plan.held.append(op.op_id)
                plan.conflicts.append(Conflict(f"cfl-{op.op_id[4:]}-invalid", op.op_id, op.store, op.record_id,
                                               path, None, current, op.record["data"], "open", at))
                log.warning("held a %s config change: merging it would leave %s invalid (%s)", name, path, message)
                continue
            if clashes:
                plan.held.append(op.op_id)
                plan.conflicts += [Conflict(f"cfl-{op.op_id[4:]}-{c.field}", op.op_id, op.store, op.record_id,
                                            c.field, c.base, c.user, c.ours, "open", at) for c in clashes]
                continue
            plan.configs[name] = merged
            plan.ops.append(op)
            continue
        if op.fields is None:
            plan.creates[op.record_id] = dict(op.record)
            plan.ops.append(op)
            continue
        if op.record_id in plan.creates:  # an edit to a record this changeset creates: fold it in
            plan.creates[op.record_id] = conflicts.set_fields(
                plan.creates[op.record_id], {f: conflicts.get_field(op.record, f) for f in op.fields})
            plan.ops.append(op)
            continue
        try:
            current, revision = store.get(op.record_id)
        except RecordNotFound:
            current, revision = {}, ""
        earlier = plan.edits.get(op.record_id)
        if earlier is not None:
            current = conflicts.set_fields(current, earlier[0])
        compared = conflicts.compare(op.base_record or {}, op.record, current, op.fields)
        if compared.conflicts:
            plan.held.append(op.op_id)
            plan.conflicts += [Conflict(f"cfl-{op.op_id[4:]}-{c.field}", op.op_id, op.store, op.record_id, c.field,
                                        c.base, c.user, c.ours, "open", at) for c in compared.conflicts]
            continue
        fields = {**(earlier[0] if earlier else {}), **compared.fields}
        plan.edits[op.record_id] = (fields, revision)
        plan.ops.append(op)
    return plan


def flush_store(name: str, store: Store, ops: Sequence[Op], *, wal: Wal, index: Index, system: SystemStore,
                core_store: str, now: datetime) -> StoreResult:
    result = StoreResult(name)
    if missing := [op.op_id for op in ops if not any(r for r in op.refs)]:
        result.refused = Check.REFS_MISSING.value
        log.warning("refused a changeset for %s: %s (operations %s carry no Refs)", name, Check.REFS_MISSING.value,
                    ", ".join(missing))
        return result
    store.fetch()
    plan = _plan(store, ops, now.timestamp())
    if plan.conflicts:
        wal.add_conflicts(plan.conflicts)
        wal.set_status(plan.held, HELD, now.timestamp(), note="conflict: waiting for the user's verdict")
        result.held = plan.held
    if not plan.ops:
        return result
    appends = list(plan.appends)
    if name == core_store:
        appends.append(_activity(plan.ops, now))
    changeset = Changeset(tuple(Create(r) for r in plan.creates.values()),
                          tuple(Edit(rid, f, rev) for rid, (f, rev) in plan.edits.items() if f),
                          tuple(appends), tuple(ConfigWrite(n, d) for n, d in plan.configs.items()),
                          summary(plan.ops), trailers(plan.ops))
    applied = store.apply(changeset)
    lost = set(applied.lost)
    if lost:  # check_then_write: the store no longer holds what was written; the user settles it
        lost_conflicts = [Conflict(f"cfl-{op.op_id[4:]}-lost", op.op_id, op.store, op.record_id, "(record)", None,
                                   None, op.record, "open", now.timestamp()) for op in plan.ops if op.record_id in lost]
        wal.add_conflicts(lost_conflicts)
        wal.set_status([c.op_id for c in lost_conflicts], HELD, now.timestamp(), note="lost write: overwritten")
        result.held += [c.op_id for c in lost_conflicts]
    stale = set(applied.stale)
    if stale:
        result.stale = sorted(stale)
        if store.capabilities().get("writes") == "conditional" or not applied.revisions:
            return result  # nothing was written; every operation stays pending for the next flush
    done = [op for op in plan.ops if op.record_id not in stale and op.record_id not in lost]
    _record(name, done, applied, wal=wal, index=index, system=system, store=store, now=now, result=result)
    return result


def _record(name: str, done: Sequence[Op], applied: Applied, *, wal: Wal, index: Index, system: SystemStore,
            store: Store, now: datetime, result: StoreResult) -> None:
    """After a changeset is applied: the ledger entry, the index rows as committed, and the ops' status."""
    if not done:
        return
    system.ensure()
    rows = [{"at": now.isoformat(), "store": name, "commit": applied.commit, "op_ids": [op.op_id for op in done],
             "refs": sorted({r for op in done for r in op.refs}), "clients": sorted({op.client for op in done}),
             "scopes": sorted({op.scope for op in done}), "on_behalf_of": on_behalf_of(),
             "configs": [{"config": op.record["config"], "proposal": op.record.get("proposal"),
                          "proposed_by": op.record.get("proposed_by"), "approved_by": op.record.get("approved_by"),
                          "user_quote": op.record.get("user_quote")} for op in done if op.kind == "config"],
             "records": [{"id": op.record_id, "kind": op.kind, "fields": list(op.fields) if op.fields else "created",
                          "hash": applied.revisions.get(op.record_id) or
                          applied.revisions.get(str(op.record.get("entry", {}).get("block_id")))}
                         for op in done]}]
    system.append(f"ledger/{now.strftime('%Y-%m')}.jsonl", rows)
    result.ledger_commit = system.commit(summary(done), trailers(done))
    result.commit = applied.commit
    for op in done:
        if op.kind == "config":  # the config as the store now holds it, live on the next call, if it validates
            config_name = str(op.record["config"])
            written = store.read_config(config_name)
            if not records.config_problems(config_name, written):
                index.put_config(name, config_name, written)
            continue
        if op.kind == "episode":
            continue
        try:
            record, revision = store.get(op.record_id)
        except RecordNotFound:
            continue
        indexing.index_record(index, name, record, revision, COMMITTED_BY)
    wal.set_status([op.op_id for op in done], "committed", now.timestamp())
    result.committed = [op.op_id for op in done]


def _by_day(rows: list[dict[str, object]]) -> dict[str, list[dict[str, object]]]:
    by_day: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        by_day.setdefault(datetime.fromtimestamp(float(str(row["at"])), UTC).date().isoformat(), []).append(row)
    return by_day


def drain_journal(journal: Journal, system: SystemStore) -> int:
    """Copy new access events to the system store's journal, one file per day, and new feedback notes beside
    them under `journal/notes/`. Returns how many lines were copied."""
    events, event_ids = journal.undrained()
    notes, note_ids = journal.undrained_notes()
    if not events and not notes:
        return 0
    system.ensure()
    for day, rows in _by_day(events).items():
        system.append(f"journal/{day}.jsonl", rows)
    for day, rows in _by_day(notes).items():
        system.append(f"journal/notes/{day}.jsonl", rows)
    journal.mark_drained(event_ids)
    journal.mark_notes_drained(note_ids)
    return len(events) + len(notes)


@dataclass(frozen=True)
class Rebuilt:
    events: int
    notes: int


def rebuild_journal(journal: Journal, system: SystemStore, force: bool = False) -> Rebuilt | None:
    """Reload the access journal from the system store when it holds more lines than the journal knows it drained
    (a new data volume, or an old copy of journal.sqlite), or always with `force`. Events and notes not drained yet
    are kept. Returns what was restored, or None when the journal was current."""
    system.ensure()
    events, notes = system.journal_lines(), system.journal_lines(notes=True)
    known_events, known_notes = journal.system_counts()
    if not force and len(events) <= known_events and len(notes) <= known_notes:
        return None
    restored = journal.restore(events, notes)
    return Rebuilt(*restored)


def rebuild_deployment_journal(force: bool = True) -> Rebuilt | None:
    """`pv-memory journal-rebuild`: the deployment's journal (PV_MEMORY_DATA_DIR) from its system store."""
    from pv_memory.storage import journal as journal_location
    from pv_memory.storage.system import SystemStore

    journal = Journal(journal_location.default_location())
    try:
        return rebuild_journal(journal, SystemStore.from_settings(), force=force)
    finally:
        journal.close()


def flush(*, wal: Wal, stores: Mapping[str, Store], index: Index, journal: Journal, system: SystemStore,
          core_store: str, now: datetime | None = None, checkpoint_ttl_hours: float = 72.0) -> Flushed:
    """Flush every pending operation now, one changeset per store, drain the access journal, and delete
    checkpoints older than their TTL."""
    now = now or datetime.now(UTC)
    journal.expire_checkpoints(now.timestamp() - checkpoint_ttl_hours * 3600)
    by_store: dict[str, list[Op]] = {}
    for op in wal.ops([PENDING]):
        by_store.setdefault(op.store, []).append(op)
    results = []
    for name, ops in by_store.items():
        store = stores.get(name)
        if store is None:
            log.warning("no store named %s is open; its %d operations wait", name, len(ops))
            continue
        results.append(flush_store(name, store, ops, wal=wal, index=index, system=system, core_store=core_store,
                                   now=now))
    views = install_views(stores, core_store=core_store, system=system, now=now)
    if drain_journal(journal, system):
        system.commit("pv-memory: access journal")
    return Flushed(results, views)


VIEW_TRAILERS = (("Refs", "dashboards"), ("Client", "pv-memory"), ("Scope", "system"))


def install_views(stores: Mapping[str, Store], *, core_store: str, system: SystemStore, now: datetime) -> list[str]:
    """Install the dashboards the core store lacks, when its deployment opted in: one attributed changeset of their
    own, recorded in the ledger. A dashboard the store already holds is never replaced."""
    store = stores.get(core_store)
    if store is None or not store.missing_views():
        return []
    store.fetch()
    trailers = (*VIEW_TRAILERS, ("On-Behalf-Of", on_behalf_of()))
    applied = store.apply(Changeset(message="pv-memory: install dashboards", trailers=trailers, views=True))
    names = sorted(key.removeprefix("view:") for key in applied.revisions if key.startswith("view:"))
    if names:
        system.ensure()
        system.append(f"ledger/{now.strftime('%Y-%m')}.jsonl", [{
            "at": now.isoformat(), "store": core_store, "commit": applied.commit, "op_ids": [], "refs": ["dashboards"],
            "clients": ["pv-memory"], "scopes": ["system"], "on_behalf_of": on_behalf_of(), "views": names}])
        system.commit("pv-memory: install dashboards", trailers)
        log.info("installed dashboards in %s: %s", core_store, ", ".join(names))
    return names


def run_if_due(memory: recall.Memory, stores: Mapping[str, Store], system: SystemStore,
               now: datetime | None = None) -> Flushed | None:
    """Flush when the policies say one is due. The policies are read at each call, so an edit takes effect
    without a restart."""
    now = now or datetime.now(UTC)
    wal = memory.wal
    if wal is None or not due(wal, memory.config("policies"), now.timestamp()):
        install_views(stores, core_store=memory.store, system=system, now=now)  # an idle deployment gets them too
        return None
    policies = memory.config("policies")
    ttl = float((((policies.get("types") or {}).get("working") or {}).get("ttl_hours")) or 72)
    return flush(wal=wal, stores=stores, index=memory.index, journal=memory.journal, system=system,
                 core_store=memory.store, now=now, checkpoint_ttl_hours=ttl)


__all__ = ["Flushed", "due", "flush", "install_views", "run_if_due", "thresholds"]

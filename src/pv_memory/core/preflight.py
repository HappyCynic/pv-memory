# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Opening a store: the checks the server runs before it trusts one. `vault-check` runs exactly these.

Backend findings come from the storage port (unknown backend, missing config, unreadable items);
record findings come from core's runtime rules. Refusing findings stop the server opening the store;
other errors skip the record they name.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pv_memory.core import records
from pv_memory.core.approvals import ApprovalState, record_approval
from pv_memory.core.labels import from_scopes
from pv_memory.storage.backends import UnknownBackend, open_store
from pv_memory.storage.port import ConfigMissing, Store, record_id_of, record_type_of

REFUSING_RULES = frozenset({"unknown_backend", "config_missing", "config_invalid", "schema_stamp"})


@dataclass(frozen=True)
class Finding:
    layer: str  # backend or records
    location: str
    rule: str
    severity: str  # error or warning
    message: str

    @property
    def refuses(self) -> bool:
        return self.rule in REFUSING_RULES

    def __str__(self) -> str:
        return f"{self.severity} [{self.layer}/{self.rule}] {self.location}: {self.message}"


class StoreRefused(RuntimeError):
    def __init__(self, findings: list[Finding]):
        super().__init__("store refused: " + "; ".join(str(f) for f in findings))
        self.findings = findings


def _config_findings(store: Store) -> list[Finding]:
    found: list[Finding] = []
    try:
        if problem := records.stamp_problem(store.stamp()):
            found.append(Finding("records", "schema stamp", "schema_stamp", "error", problem))
    except ConfigMissing:
        pass  # reported once, below, when the policies config is read
    for name in records.CONFIG_NAMES:
        try:
            config = store.read_config(name)
        except ConfigMissing as e:
            found.append(Finding("backend", e.location, "config_missing", "error", str(e)))
            continue
        for path, message in records.config_problems(name, config):
            found.append(Finding("records", f"config {name}: {path}", "config_invalid", "error", message))
    return found


def _record_findings(store: Store) -> list[Finding]:
    found: list[Finding] = []
    try:
        labels = from_scopes(store.read_config("scopes"))
    except ConfigMissing:
        labels = from_scopes(None)
    seen: dict[str, str] = {}
    for entry in store.entries():
        if entry.record is not None and (rid := record_id_of(entry.record)):
            if str(rid) in seen:
                found.append(Finding("records", f"{rid} at {entry.location}", "duplicate_id", "error",
                                     f"the id is also held by {seen[str(rid)]}; give one of the notes its own id"))
            seen.setdefault(str(rid), entry.location)
        if entry.record is None:
            found.append(Finding("backend", entry.location, "unreadable", "error", entry.problem or "could not be read"))
            continue
        if missing := records.missing_fields(entry.record):
            where = f"{entry.record.get('id') or entry.record.get('name') or '(no id)'} at {entry.location}"
            message = f"{record_type_of(entry.record)} record is missing {', '.join(missing)}; it is skipped"
            found.append(Finding("records", where, "missing_field", "error", message))
        elif records.memory_type_of(entry.record) is not None and "sensitivity" in entry.record \
                and not labels.defines(labels.of(entry.record)):
            where = f"{record_id_of(entry.record)} at {entry.location}"
            message = (f"label {labels.of(entry.record)!r} is not defined in the scopes config's `labels`, so the "
                       "record is skipped; correct the label or define it")
            found.append(Finding("records", where, "label_undefined", "error", message))
        elif lapsed := _approval_problem(entry.record):
            where = f"{record_id_of(entry.record)} at {entry.location}"
            found.append(Finding("records", where, "approval_lapsed", "warning", lapsed))
    return found


def _approval_problem(record: dict[str, Any]) -> str | None:
    """A skill marked approved, or a pin, whose approval no longer matches its content. Re-approving needs
    memory_verdict (Phase 2); until then the warning keeps the lapse from going unnoticed."""
    kind = record_type_of(record)
    meta = record.get("metadata")
    approved_skill = kind == "procedural" and isinstance(meta, dict) and meta.get("status") == "approved"
    if not (approved_skill or kind == "pinned") or record_approval(record) is ApprovalState.APPROVED:
        return None
    if approved_skill:
        return "approved_rev does not match the skill's content, so recall withholds it until it is approved again"
    return "approved_rev does not match the pin's content, so recall returns it flagged `approval: lapsed`"


def check_store(kind: str | None, location: str | Path) -> list[Finding]:
    """Every finding for one store: what `vault-check` prints."""
    try:
        store = open_store(kind, location)
    except UnknownBackend as e:
        return [Finding("backend", str(location), "unknown_backend", "error", str(e))]
    return _config_findings(store) + _record_findings(store)


def open_checked(kind: str | None, location: str | Path) -> Store:
    """Open a store for use, refusing it when a refusing check fails."""
    try:
        store = open_store(kind, location)
    except UnknownBackend as e:
        raise StoreRefused([Finding("backend", str(location), "unknown_backend", "error", str(e))]) from e
    if refusing := [f for f in _config_findings(store) if f.refuses]:
        raise StoreRefused(refusing)
    return store


def usable_records(store: Store, record_type: str) -> Iterator[dict[str, Any]]:
    """The records core may rely on: decoded, of the type asked for, with every required field."""
    return (r for r in store.records(record_type) if records.usable(r))

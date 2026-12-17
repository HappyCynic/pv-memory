# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The storage port: the only surface core uses to reach a notes app.

Phase 0 shipped the read half; Phase 1 adds single-record reads and the change feed; Phase 2 adds the write half,
`apply(changeset)`. Later phases grow it to the full contract in the design (history, forget, purge).
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

# Each capability and the values a backend may declare for it (design: Capability profile).
CAPABILITIES: Mapping[str, frozenset[str]] = {
    "history": frozenset({"git", "native", "none"}),
    "properties": frozenset({"typed", "flat", "embedded"}),
    "append": frozenset({"native", "emulated"}),
    "change_feed": frozenset({"diff", "webhook", "poll"}),
    "proposals": frozenset({"branch", "staged"}),
    "purge": frozenset({"rewrite", "native", "best_effort"}),
    "generated_regions": frozenset({"fenced", "block", "none"}),
    "attachments": frozenset({"native", "linked", "none"}),
    "views": frozenset({"native", "template", "none"}),
    "residency": frozenset({"local", "self_hosted", "cloud"}),
    "writes": frozenset({"conditional", "check_then_write"}),
}


def record_type_of(record: Mapping[str, Any]) -> str | None:
    """A canonical record's type. Procedural records keep Agent Skills frontmatter, so theirs is
    `metadata.pv_type`; every other record carries `type`."""
    meta = record.get("metadata")
    if isinstance(meta, Mapping) and meta.get("pv_type") == "procedural":
        return "procedural"
    value = record.get("type")
    return value if isinstance(value, str) else None


def record_id_of(record: Mapping[str, Any]) -> str | None:
    """A canonical record's key in its store. Agent Skills carry no `id`, so a procedural record is keyed by its
    `name`, which the format requires to match its folder; every other record carries `id`."""
    value = record.get("name") if record_type_of(record) == "procedural" else record.get("id")
    return value if isinstance(value, str) and value else None


class ConfigMissing(LookupError):
    """A named config the store must hold is absent. `location` is the backend's own description of where."""

    def __init__(self, name: str, location: str):
        super().__init__(f"config {name!r} is missing: expected at {location}")
        self.name = name
        self.location = location


class RecordNotFound(LookupError):
    def __init__(self, record_id: str):
        super().__init__(f"no record with id {record_id!r} in this store")
        self.record_id = record_id


class CursorExpired(LookupError):
    """A change-feed cursor the store can no longer read from, such as one from before a history rewrite.
    The caller rebuilds from a full read instead."""


@dataclass(frozen=True)
class Entry:
    """One stored item: its canonical record, or the reason the backend could not decode it.
    `location` is opaque to core and only shown to people. `revision` changes whenever the item does."""

    location: str
    record: dict[str, Any] | None
    problem: str | None = None
    revision: str | None = None


@dataclass(frozen=True)
class Change:
    """A record changed outside pv-memory: its current form and revision, or a tombstone when it was deleted."""

    record_id: str
    record: dict[str, Any] | None
    revision: str | None

    @property
    def deleted(self) -> bool:
        return self.record is None


@dataclass(frozen=True)
class Changes:
    """What changed since a cursor, and the cursor to read from next. Items the backend could not
    decode are reported in `problems`, not as changes; edited configs are named in `configs`."""

    changes: list[Change]
    cursor: str
    problems: list[Entry] = field(default_factory=list)
    configs: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Arrival:
    """A revision that reached the server's copy of the store, with when it was made upstream."""

    revision: str
    made_at: float


# Fields pv-memory may set on an existing record, per collection; every other field and the body belong to the user.
# A dotted name is a field inside a nested mapping (a skill's `metadata`).
MACHINE_OWNED: Mapping[str, frozenset[str]] = {
    "semantic": frozenset({"superseded_by", "valid_to", "merged_into", "tier", "ratification", "override_reason",
                           "trust", "attribution", "verdict_rev"}),
    "quarantine": frozenset({"review", "corroborated_by"}),
    "pin_request": frozenset({"review", "pin", "statement"}),  # pv-memory files it; a `change` verdict rewords it
    "pinned": frozenset({"approved_by", "approved_rev", "approved_at"}),
    "procedural": frozenset({"metadata.status", "metadata.approved_by", "metadata.approved_rev",
                             "metadata.approved_at"}),
    "reference": frozenset(),
    "attachment": frozenset({"extraction"}),
    "inbox_note": frozenset({"ingested", "id"}),  # the user's text and label stay theirs; the id is pinned once
    "entity": frozenset({"aliases"}),  # the user's note; pv-memory adds an alias only on the user's approval
    "alias_proposal": frozenset({"review"}),
}


@dataclass(frozen=True)
class Create:
    """A new record, in canonical form (a `body` is optional)."""

    record: Mapping[str, Any]


@dataclass(frozen=True)
class Edit:
    """New values for machine-owned fields of an existing record, made against `base_rev`. None removes a field."""

    record_id: str
    fields: Mapping[str, Any]
    base_rev: str


@dataclass(frozen=True)
class Append:
    """An entry appended to an append-only log (an episode log), created with `log`'s fields when missing."""

    log: Mapping[str, Any]
    entry: Mapping[str, Any]


@dataclass(frozen=True)
class ConfigWrite:
    """A named config's new contents (`scopes`, `authorities` or `policies`), written in the backend's own format.
    Core has already compared it with the store's current config, so the backend writes it as given."""

    name: str
    data: Mapping[str, Any]


@dataclass(frozen=True)
class Changeset:
    """What one flush writes to one store, as one unit, with the commit message and trailers that attribute it."""

    creates: tuple[Create, ...] = ()
    edits: tuple[Edit, ...] = ()
    appends: tuple[Append, ...] = ()
    configs: tuple[ConfigWrite, ...] = ()
    message: str = ""
    trailers: tuple[tuple[str, str], ...] = ()
    views: bool = False  # also install the backend's shipped views the store lacks, never replacing one it holds


@dataclass(frozen=True)
class Applied:
    """What a changeset did: each written record's new revision, the records whose base was stale (nothing was
    written for them), and, on a check_then_write backend, writes the verification read did not find."""

    revisions: Mapping[str, str]
    stale: tuple[str, ...] = ()
    lost: tuple[str, ...] = ()
    commit: str | None = None


class UserFieldEdit(ValueError):
    """A changeset tried to change a field, or a body, that the record's collection gives to the user."""

    def __init__(self, record_id: str, field: str):
        super().__init__(f"{field!r} of {record_id} belongs to the user; pv-memory only edits machine-owned fields")
        self.record_id = record_id
        self.field = field


def check_machine_owned(record: Mapping[str, Any], edit: Edit) -> None:
    """Refuse an edit that touches anything outside the record's machine-owned fields."""
    allowed = MACHINE_OWNED.get(record_type_of(record) or "", frozenset())
    for name in edit.fields:
        if name not in allowed:
            raise UserFieldEdit(edit.record_id, name)


class Store(Protocol):
    kind: str

    def read_config(self, name: str) -> dict[str, Any]:
        """The config named `authorities`, `policies` or `scopes`, as a mapping. Raises ConfigMissing."""
        ...

    def stamp(self) -> int | None:
        """The store's `pv_memory_schema` version, or None if it declares none. Raises ConfigMissing."""
        ...

    def capabilities(self) -> Mapping[str, str]:
        """The backend's capability profile: one value per name in CAPABILITIES."""
        ...

    def missing_views(self) -> list[str]:
        """Names of the shipped views (dashboards) this store lacks, when the deployment opted in to installing
        them; empty when it did not, or when the backend ships none."""
        ...

    def entries(self) -> Iterator[Entry]:
        """Every stored item in canonical form: flat fields, links as ids, plus `body`."""
        ...

    def records(self, record_type: str) -> Iterator[dict[str, Any]]:
        """Every decoded record whose `type` is record_type, unfiltered by core's rules."""
        ...

    def fetch(self) -> list[Arrival]:
        """Bring the server's copy up to date and return the revisions that arrived."""
        ...

    def get(self, record_id: str) -> tuple[dict[str, Any], str]:
        """One canonical record by id, with its current revision. Raises RecordNotFound."""
        ...

    def changes(self, since: str | None) -> Changes:
        """Records changed since a cursor, with a new cursor. With no cursor, only a baseline cursor.
        Raises CursorExpired when the store can no longer read from `since`."""
        ...

    def apply(self, changeset: Changeset) -> Applied:
        """Write a changeset. Each edit names the base revision it was made against; a record whose current
        revision differs is reported in `stale`. A `writes: conditional` backend then writes nothing at all; a
        `check_then_write` backend checks each base, writes the rest, re-reads what it wrote and reports any write
        it no longer finds in `lost`. Raises UserFieldEdit before writing anything when an edit touches a field
        outside the record's machine-owned fields."""
        ...

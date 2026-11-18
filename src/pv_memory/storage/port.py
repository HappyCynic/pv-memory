"""The storage port: the only surface core uses to reach a notes app.

Phase 0 shipped the read half; Phase 1 adds single-record reads and the change feed. Later phases
grow it to the full contract in the design (apply, history, forget, purge).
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

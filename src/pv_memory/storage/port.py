"""The storage port: the only surface core uses to reach a notes app.

Phase 0 ships the read half. Later phases grow it to the full contract in the design
(get, apply, changes, history, forget, purge).
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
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


class ConfigMissing(LookupError):
    """A named config the store must hold is absent. `location` is the backend's own description of where."""

    def __init__(self, name: str, location: str):
        super().__init__(f"config {name!r} is missing: expected at {location}")
        self.name = name
        self.location = location


@dataclass(frozen=True)
class Entry:
    """One stored item: its canonical record, or the reason the backend could not decode it.
    `location` is opaque to core and only shown to people."""

    location: str
    record: dict[str, Any] | None
    problem: str | None = None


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

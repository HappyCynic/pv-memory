"""The storage port: the only surface core uses to reach a notes app.

Phase 0 needs reads only. Later phases grow it to the full contract in the design
(get, apply, changes, history, forget, purge, stamp, capabilities).
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol


class Store(Protocol):
    kind: str

    def read_config(self, name: str) -> dict[str, Any]:
        """The YAML config block named `authorities`, `policies` or `scopes`, as a mapping."""
        ...

    def records(self, record_type: str) -> Iterator[dict[str, Any]]:
        """Every record of one type, in canonical form: flat fields, links as ids, plus `body`."""
        ...

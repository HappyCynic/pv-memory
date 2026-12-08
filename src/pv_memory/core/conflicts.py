"""Conflicts: three-way, field-by-field comparison at flush time, the same on every backend (design: Write path).

pv-memory only creates records or edits machine-owned fields. Each pending field edit keeps the record it was made
against (its base). At flush time core compares base, pending and current values field by field: an edit to a
field the user left alone is applied on top of the current record, so the user's other edits stay; the same value
on both sides is no conflict; the same field changed to different values is never auto-resolved. The operation
waits in the log, and memory_review asks the user to settle it.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FieldConflict:
    field: str
    base: Any
    user: Any  # the value the user (or a sync service) put in the store
    ours: Any  # the value the pending operation sets


@dataclass(frozen=True)
class Comparison:
    """What to write for one pending edit, and what conflicts with the user."""

    fields: dict[str, Any]  # fields to write on top of the current record (equal values left out)
    conflicts: tuple[FieldConflict, ...]


def get_field(record: Mapping[str, Any], name: str) -> Any:
    """A field's value; a dotted name reads inside a nested mapping (a skill's `metadata.status`)."""
    parent, _, child = name.partition(".")
    if not child:
        return record.get(name)
    nested = record.get(parent)
    return nested.get(child) if isinstance(nested, Mapping) else None


def set_fields(record: Mapping[str, Any], fields: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of the record with the fields set; None removes one. Dotted names write inside a nested mapping."""
    out = dict(record)
    for name, value in fields.items():
        parent, _, child = name.partition(".")
        target: dict[str, Any] = out
        if child:
            target = dict(out.get(parent) or {})
            out[parent] = target
            name = child
        if value is None:
            target.pop(name, None)
        else:
            target[name] = value
    return out


def _norm(value: Any) -> Any:
    return None if value in (None, "") else str(value) if not isinstance(value, (list, dict, bool, int, float)) \
        else value


def compare(base: Mapping[str, Any], pending: Mapping[str, Any], current: Mapping[str, Any],
            fields: Sequence[str]) -> Comparison:
    """Compare one pending edit's fields against the record as the store holds it now."""
    write: dict[str, Any] = {}
    conflicts = []
    for name in fields:
        was, ours = _norm(get_field(base, name)), _norm(get_field(pending, name))
        now = _norm(get_field(current, name))
        if now == ours:
            continue
        if now == was:
            write[name] = get_field(pending, name)
        else:
            conflicts.append(FieldConflict(name, get_field(base, name), get_field(current, name),
                                           get_field(pending, name)))
    return Comparison(write, tuple(conflicts))

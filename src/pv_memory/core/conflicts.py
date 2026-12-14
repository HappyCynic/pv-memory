# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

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


_MISSING = object()


def _leaves(data: Any, prefix: tuple[str, ...] = ()) -> dict[tuple[str, ...], Any]:
    """Every leaf of nested mappings by its key path; lists and scalars are leaves."""
    if isinstance(data, Mapping) and data:
        out: dict[tuple[str, ...], Any] = {}
        for key, value in data.items():
            out.update(_leaves(value, (*prefix, str(key))))
        return out
    return {prefix: data}


def _put(target: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    """Set a leaf; _MISSING removes it, and with it every mapping the removal leaves empty (a removed client goes
    entirely, never as an empty entry)."""
    if value is _MISSING:
        trail = [target]
        for key in path[:-1]:
            node = trail[-1].get(key)
            if not isinstance(node, dict):
                return
            trail.append(node)
        trail[-1].pop(path[-1], None)
        for depth in range(len(path) - 1, 0, -1):
            if trail[depth]:
                break
            trail[depth - 1].pop(path[depth - 1], None)
        return
    node = target
    for key in path[:-1]:
        if not isinstance(node.get(key), dict):
            node[key] = {}
        node = node[key]
    node[path[-1]] = value


def compare_config(base: Mapping[str, Any], ours: Mapping[str, Any],
                   current: Mapping[str, Any]) -> tuple[dict[str, Any], tuple[FieldConflict, ...]]:
    """A config change compared three ways, leaf by leaf: the merged config to write (the store's current config
    with our changed leaves on top), and the leaves both sides changed differently, which wait for the user."""
    import copy

    was, mine, now = _leaves(base), _leaves(ours), _leaves(current)
    merged: dict[str, Any] = copy.deepcopy(dict(current))
    conflicts = []
    for path in sorted(set(was) | set(mine)):
        b, o, c = was.get(path, _MISSING), mine.get(path, _MISSING), now.get(path, _MISSING)
        if o == b or c == o:
            continue
        if c == b:
            _put(merged, path, o)
        else:
            conflicts.append(FieldConflict(".".join(path), None if b is _MISSING else b,
                                           None if c is _MISSING else c, None if o is _MISSING else o))
    return merged, tuple(conflicts)

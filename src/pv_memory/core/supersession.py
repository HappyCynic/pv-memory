# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Deterministic currency: for cardinality-one predicates the latest valid_from wins.

Ties break on recorded_at. No LLM decides what is current.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from itertools import pairwise


@dataclass(frozen=True)
class ClaimVersion:
    id: str
    subject: str
    predicate: str
    cardinality: str
    valid_from: date
    recorded_at: datetime


@dataclass(frozen=True)
class Resolution:
    id: str
    is_current: bool
    valid_to: date | None
    superseded_by: str | None


def resolve(claims: Iterable[ClaimVersion]) -> dict[str, Resolution]:
    """Return a resolution per claim id. Cardinality-many claims are always current."""
    out: dict[str, Resolution] = {}
    groups: dict[tuple[str, str], list[ClaimVersion]] = defaultdict(list)
    for c in claims:
        if c.cardinality == "one":
            groups[(c.subject, c.predicate)].append(c)
        else:
            out[c.id] = Resolution(c.id, True, None, None)
    for versions in groups.values():
        ordered = sorted(versions, key=lambda v: (v.valid_from, v.recorded_at))
        for older, newer in pairwise(ordered):
            out[older.id] = Resolution(older.id, False, newer.valid_from, newer.id)
        last = ordered[-1]
        out[last.id] = Resolution(last.id, True, None, None)
    return out

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

from datetime import date, datetime

from pv_memory.core.supersession import ClaimVersion, resolve


def _c(i, vf, ra, card="one"):
    return ClaimVersion(i, "jane-doe", "works_at", card, vf, ra)


def test_recall__deterministic_currency__later_valid_from_wins():
    old = _c("clm-A", date(2026, 3, 1), datetime(2026, 3, 2))
    new = _c("clm-B", date(2026, 10, 14), datetime(2026, 10, 21))
    r = resolve([new, old])
    assert r["clm-B"].is_current and not r["clm-A"].is_current
    assert r["clm-A"].valid_to == date(2026, 10, 14) and r["clm-A"].superseded_by == "clm-B"


def test_recall__deterministic_currency__tie_broken_by_recorded_at():
    a = _c("clm-A", date(2026, 10, 14), datetime(2026, 10, 14, 9))
    b = _c("clm-B", date(2026, 10, 14), datetime(2026, 10, 14, 17))
    assert resolve([a, b])["clm-B"].is_current


def test_recall__deterministic_currency__cardinality_many_accumulates():
    a = _c("clm-A", date(2026, 1, 1), datetime(2026, 1, 1), card="many")
    b = _c("clm-B", date(2026, 2, 1), datetime(2026, 2, 1), card="many")
    r = resolve([a, b])
    assert r["clm-A"].is_current and r["clm-B"].is_current

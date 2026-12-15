# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""ACT-R base-level activation with Petrov's (2006) hybrid approximation.

B = ln( sum_{j<=k} t_j^-d + (n-k) * (t_n^(1-d) - t_k^(1-d)) / ((1-d) * (t_n - t_k)) )

Lags are in days and floored so a just-used item cannot dominate. When n <= k the
result equals the exact ACT-R sum over all uses.
"""
from __future__ import annotations

import math
from collections.abc import Sequence

from pv_memory.core.types import Tier


def exact_base_level(lags_days: Sequence[float], d: float, floor: float = 0.1) -> float:
    """Exact ACT-R base level over every use."""
    _check_d(d)
    if not lags_days:
        raise ValueError("at least one use (creation) is required")
    return math.log(sum(max(t, floor) ** -d for t in lags_days))


def base_level(
    recent_lags_days: Sequence[float],
    lifetime_days: float,
    n_uses: int,
    d: float,
    k: int = 20,
    floor: float = 0.1,
) -> float:
    """Hybrid base level: exact terms for the k most recent uses, closed form for the rest.

    recent_lags_days: days since each recent use (pass all of them when n_uses <= k).
    lifetime_days: days since creation (t_n). n_uses counts creation as a use.
    """
    _check_d(d)
    if n_uses < 1 or not recent_lags_days:
        raise ValueError("at least one use (creation) is required")
    lags = sorted(max(t, floor) for t in recent_lags_days)[:k]
    exact = sum(t ** -d for t in lags)
    older = n_uses - len(lags)
    if older <= 0:
        return math.log(exact)
    t_k = lags[-1]
    t_n = max(lifetime_days, t_k)
    if t_n - t_k < 1e-9:
        tail = older * t_k ** -d
    else:
        tail = older * (t_n ** (1 - d) - t_k ** (1 - d)) / ((1 - d) * (t_n - t_k))
    return math.log(exact + tail)


def activation(
    base: float,
    *,
    range_days: float = 0.0,
    salience: float = 0.0,
    similarity: float = 0.0,
    distrust: float = 0.0,
    beta_range: float = 0.3,
    tau_range_days: float = 30.0,
    beta_sal: float = 0.5,
    s_max: float = 0.8,
    beta_rel: float = 1.0,
    beta_trust: float = 2.0,
) -> float:
    """Full activation A_i(t, q). Only `similarity` depends on the query."""
    return (
        base
        + beta_range * math.log(1 + max(range_days, 0.0) / tau_range_days)
        + beta_sal * min(max(salience, 0.0), s_max)
        + beta_rel * similarity
        - beta_trust * distrust
    )


def tier_for(a: float, tau: float, *, hot_margin: float = 1.0, cold_for_days: float = 0.0, dormant_after_days: float = 180.0) -> Tier:
    """Map activation to a tier. Dormant means cold for longer than dormant_after_days."""
    if a >= tau + hot_margin:
        return Tier.HOT
    if a >= tau:
        return Tier.WARM
    return Tier.DORMANT if cold_for_days >= dormant_after_days else Tier.COLD


def _check_d(d: float) -> None:
    if not 0.0 < d < 1.0:
        raise ValueError("decay d must be in (0, 1)")

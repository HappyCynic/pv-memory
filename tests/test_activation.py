# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import math

import pytest

from pv_memory.core.activation import activation, base_level, exact_base_level, tier_for
from pv_memory.core.types import Tier


def test_recall__activation__exact_for_few_uses():
    lags = [0.5, 3.0, 10.0, 40.0, 90.0]
    assert base_level(lags, lifetime_days=90.0, n_uses=5, d=0.5) == pytest.approx(exact_base_level(lags, 0.5), abs=1e-9)


def test_recall__activation__power_law_decay():
    a1 = base_level([10.0], lifetime_days=10.0, n_uses=1, d=0.5)
    a2 = base_level([20.0], lifetime_days=20.0, n_uses=1, d=0.5)
    assert a2 < a1
    assert a1 - a2 == pytest.approx(0.5 * math.log(2), abs=1e-9)


def test_recall__activation__lag_floor_caps_fresh_items():
    assert base_level([0.0], 0.0, 1, d=0.5) == base_level([0.1], 0.1, 1, d=0.5)


def test_recall__activation__hybrid_close_to_exact_for_uniform_history():
    lags = [float(i) for i in range(1, 201)]  # one use per day for 200 days
    exact = exact_base_level(lags, 0.5)
    hybrid = base_level(lags[:20], lifetime_days=200.0, n_uses=200, d=0.5, k=20)
    assert hybrid == pytest.approx(exact, abs=0.05)


def test_recall__activation__invalid_decay_rejected():
    with pytest.raises(ValueError):
        base_level([1.0], 1.0, 1, d=1.0)


def test_recall__activation__distrust_lowers_score():
    assert activation(0.0, distrust=1.0) < activation(0.0)


def test_recall__activation__tiers():
    assert tier_for(0.5, tau=-1.0) is Tier.HOT
    assert tier_for(-0.5, tau=-1.0) is Tier.WARM
    assert tier_for(-2.0, tau=-1.0) is Tier.COLD
    assert tier_for(-2.0, tau=-1.0, cold_for_days=200) is Tier.DORMANT

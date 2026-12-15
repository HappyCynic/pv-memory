# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import pytest

from pv_memory.core.rules import Check, Outcome, Result, RulesEngine, phase_not_enabled


def _engine():
    return RulesEngine({Check.HAS_USER_QUOTE: lambda ctx: Result(Check.HAS_USER_QUOTE, Outcome.PASS if ctx.get("quote") else Outcome.BLOCK, "quote required")})


def test_core_architecture__closed_check_vocabulary__unknown_check_rejected():
    with pytest.raises(ValueError):
        _engine().gate("remember", ["has_user_quote", "vibes_ok"])


def test_rules__override_recorded_instead_of_block():
    eng = _engine()
    gate = eng.gate("remember", ["has_user_quote"], overridable=["has_user_quote"])
    blocked = eng.evaluate(gate, {})
    assert not blocked.allowed
    overridden = eng.evaluate(gate, {}, override_reason="user said so earlier")
    assert overridden.allowed and overridden.results[0].outcome is Outcome.OVERRIDE


def test_core_architecture__agent_readable_refusals__write_tool_before_phase2():
    for tool, phase in (("memory_remember", 2), ("memory_forget", 3)):
        r = phase_not_enabled(tool, phase).to_dict()
        assert r["rule"] == "phase_not_enabled" and "memory_recall" in r["allowed"] and f"Phase {phase}" in r["message"]
        assert "do not work around" in r["instruction"].lower()


def _read(**ctx):
    from datetime import date

    from pv_memory.core.rules import read_engine

    engine, gate = read_engine()
    base = {"record_id": "clm-1", "window": (date(2026, 3, 1), None), "at": date(2026, 11, 13), "quarantined": False,
            "label": "general", "read_labels": {"general"}, "suppressed": set(), "predicate": "works_at",
            "blocked_predicates": {"in_stock"}}
    decision = engine.evaluate(gate, {**base, **ctx})
    return decision.allowed, [r.check.value for r in decision.lacking]


def test_core_architecture__closed_check_vocabulary__read_checks_in_vocabulary():
    from pv_memory.core.rules import READ_CHECKS, read_engine

    _, gate = read_engine()
    assert set(gate.checks) == set(READ_CHECKS) and all(isinstance(c, Check) for c in READ_CHECKS)


def test_core_architecture__closed_check_vocabulary__read_checks_block():
    from datetime import date

    assert _read() == (True, [])
    assert _read(window=(date(2026, 3, 1), date(2026, 10, 14))) == (False, ["valid_now"])
    assert _read(window=(date(2026, 12, 1), None)) == (False, ["valid_now"])
    assert _read(window=(date(2026, 3, 1), date(2026, 10, 14)), at=None) == (True, [])  # historical mode
    assert _read(quarantined=True) == (False, ["not_quarantined"])
    assert _read(label="family") == (False, ["in_read_scope"])
    assert _read(suppressed={"clm-1"}) == (False, ["not_suppressed"])
    assert _read(predicate="in_stock") == (False, ["not_mastered"])


def test_core_architecture__closed_check_vocabulary__write_and_identity_checks_in_vocabulary():
    from pv_memory.core.identity import IDENTITY_CHECKS
    from pv_memory.core.rules import WRITE_CHECKS, Check, write_engine

    _, gate = write_engine()
    assert set(gate.checks) == set(WRITE_CHECKS) <= set(Check)
    assert set(IDENTITY_CHECKS) == {Check.TOKEN_ALLOWS_CLIENT}
    for name in ("attachments_exist", "stale_revision", "refs_missing", "token_allows_client"):
        assert Check(name)
    assert "credential_required" not in {c.value for c in Check}

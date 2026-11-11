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
    r = phase_not_enabled("memory_remember", 2).to_dict()
    assert r["rule"] == "phase_not_enabled" and "memory_recall" in r["allowed"]
    assert "do not work around" in r["instruction"].lower()

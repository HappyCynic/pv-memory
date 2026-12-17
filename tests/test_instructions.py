# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Client instructions are generated from configuration and memory, never shipped as fixed text."""
from pathlib import Path

from pv_memory.core.instructions import for_vault, render

SCOPES = {
    "clients": {
        "writer": {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"], "verdicts": True},
        "reader": {"write_mode": "none", "may_write": [], "read_labels": ["general", "personal"], "verdicts": False},
        "tight": {"write_mode": "direct", "may_write": [], "read_labels": ["general"], "verdicts": False,
                  "instructions_max_chars": 1200},
    }
}
AUTHORITIES = {
    "domains": {
        "calendar": {"master": "pim-server", "memory_may_store": [], "blocked_predicates": []},
        "contacts": {"master": "pim-server", "memory_may_store": [], "blocked_predicates": []},
        "pantry": {"master": "pantry-server", "memory_may_store": [], "blocked_predicates": []},
    }
}


def test_instructions__generated_from_config__masters_come_from_registry():
    text = render("writer", SCOPES, AUTHORITIES).text
    assert "calendar, contacts → pim-server; pantry → pantry-server" in text
    assert "memory_context (client: writer)" in text


def test_instructions__generated_from_config__read_only_scope_gets_candidates_variant():
    text = render("reader", SCOPES, AUTHORITIES).text
    assert "Memory candidates" in text
    assert "memory_remember" not in text


def test_instructions__generated_from_config__verdict_step_follows_scope():
    assert "memory_verdict" in render("writer", SCOPES, AUTHORITIES).text
    assert "memory_verdict" not in render("reader", SCOPES, AUTHORITIES).text


def test_instructions__pins_from_memory__filtered_by_read_labels():
    pins = [{"statement": "Prefers aisle seats", "sensitivity": "general"},
            {"statement": "Private pin", "sensitivity": "health"},
            {"statement": "Unlabeled pin"}]
    result = render("writer", SCOPES, AUTHORITIES, pins)
    assert "Prefers aisle seats" in result.text
    assert "Private pin" not in result.text and "Unlabeled pin" not in result.text
    assert "Unlabeled pin" in render("reader", SCOPES, AUTHORITIES, pins).text


def test_instructions__pins_from_memory__lapsed_pin_marked():
    from pv_memory.core.approvals import approvable_text, content_rev

    pin = {"id": "pin-01JB00000001", "type": "pinned", "statement": "Never book flights before 9 am",
           "sensitivity": "general", "approved_by": "user"}
    approved = {**pin, "approved_rev": content_rev(approvable_text(pin))}
    edited = {**approved, "statement": "Never book flights before 10 am"}
    result = render("writer", SCOPES, AUTHORITIES, [approved])
    assert "- Never book flights before 9 am\n" in result.text + "\n" and result.pins_lapsed == 0
    result = render("writer", SCOPES, AUTHORITIES, [edited])
    assert "- Never book flights before 10 am (edited since the user approved it)" in result.text
    assert result.pins_included == 1 and result.pins_lapsed == 1


def test_instructions__pins_from_memory__dropped_when_over_budget():
    pins = [{"statement": f"Constraint number {i} " + "x" * 80, "sensitivity": "general"} for i in range(20)]
    result = render("tight", SCOPES, AUTHORITIES, pins)
    assert result.fits
    assert result.pins_dropped > 0 and result.pins_included + result.pins_dropped == 20


def test_instructions__generated_from_config__unknown_client_refused():
    try:
        render("nobody", SCOPES, AUTHORITIES)
    except KeyError as e:
        assert "writer" in str(e)
    else:
        raise AssertionError("expected KeyError")


def test_instructions__generated_from_config__template_vault_fits_every_client():
    for client in ("claude", "claude-code", "chatgpt", "gemini", "muse"):
        result = for_vault("obsidian", Path("vault-templates/mem-core"), client)
        assert result.fits, (client, len(result.text))


def test_instructions__pins_from_memory__unlabelled_pin_uses_the_deployment_default():
    from pv_memory.core.instructions import render

    scopes = {"labels": {"general": "g", "family": "f"}, "default_label": "family",
              "clients": {"gemini": {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["family"],
                                     "verdicts": False}}}
    pins = [{"id": "pin-01JB00000001", "statement": "Call me Jane"},
            {"id": "pin-01JB00000002", "statement": "Never on Sundays", "sensitivity": "legal"}]
    text = render("gemini", scopes, {"domains": {}}, pins).text
    assert "Call me Jane" in text and "Never on Sundays" not in text


def test_instructions__generated_from_config__built_in_memory_follows_scope():
    from pv_memory.core.instructions import render

    base = {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"], "verdicts": False}
    scopes = {"clients": {"a": {**base, "built_in_memory": "keep_out"}, "b": dict(base),
                          "c": {**base, "built_in_memory": "allowed"}}}
    texts = {c: render(c, scopes, {"domains": {}}).text for c in ("a", "b", "c")}
    assert "Keep personal facts out of built-in memory." in texts["a"]
    assert "Keep personal facts out of built-in memory." in texts["b"]
    assert "built-in memory" not in texts["c"] and "system of record" in texts["c"]


def test_instructions__generated_from_config__onboarding_offered_by_clients_that_may_configure():
    from pv_memory.core.instructions import render

    base = {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"]}
    scopes = {"clients": {"judge": {**base, "verdicts": True}, "other": {**base, "verdicts": False}}}
    judge = render("judge", scopes, {"domains": {}}).text
    other = render("other", scopes, {"domains": {}}).text
    assert "onboarding: pending" in judge and "onboarding prompt (client: judge)" in judge
    assert "onboarding" not in other


def test_instructions__inbox_step__review_step_covers_the_inbox():
    judge_only = {"write_mode": "none", "may_write": [], "read_labels": ["general"], "verdicts": True}
    scopes = {"clients": {**SCOPES["clients"], "judge-only": judge_only}}
    writer = render("writer", scopes, AUTHORITIES)
    assert "user_inbox" in writer.text and writer.fits
    for other in ("reader", "judge-only"):  # no verdicts, or verdicts but no writes: no inbox step
        made = render(other, scopes, AUTHORITIES)
        assert "user_inbox" not in made.text and made.fits


def test_instructions__drafting_step__step_follows_scope():
    drafter = {**SCOPES["clients"]["writer"], "may_write": ["semantic", "inbox_draft"]}
    scopes = {"clients": {**SCOPES["clients"], "drafter": drafter}}
    assert "memory_draft_note" in render("drafter", scopes, AUTHORITIES).text
    assert "memory_draft_note" not in render("writer", scopes, AUTHORITIES).text
    template = for_vault(None, Path("vault-templates/mem-core"), "claude")  # the template's claude may draft
    assert "memory_draft_note" in template.text and len(template.text) <= 1500


def test_instructions__generated_from_config__scoped_domain_omitted():
    scoped = {"domains": {**AUTHORITIES["domains"],
                          "calendar-work": {"master": "work-server", "memory_may_store": [], "blocked_predicates": [],
                                            "clients": ["reader"]}}}
    assert "work-server" not in render("writer", SCOPES, scoped).text
    assert "calendar-work → work-server" in render("reader", SCOPES, scoped).text


def test_instructions__room_within_the_budget__worst_case_fits_with_a_pin():
    masters = ["pim-server", "work-suite", "inventory-server", "travel-server"]
    names = ["calendar", "contacts", "email", "reminders", "calendar-work", "email-work", "files-work",
             "files-personal", "pantry", "recipes", "trips", "tv-movies"]
    registry = {"domains": {n: {"master": masters[i % 4], "memory_may_store": [], "blocked_predicates": []}
                            for i, n in enumerate(names)}}
    scopes = {"labels": {"personal": "About you."}, "default_label": "personal", "clients": {
        "claude-code-personal": {"write_mode": "direct", "read_labels": ["personal"], "verdicts": True,
                                 "built_in_memory": "keep_out",
                                 "may_write": ["semantic", "episodic", "reference", "working", "attachment",
                                               "pin_request", "skill_proposal", "inbox_draft"]}}}
    pin = {"statement": "x" * 100, "sensitivity": "personal"}
    result = render("claude-code-personal", scopes, registry, [pin])
    assert result.pins_included == 1 and result.fits and len(result.text) <= 1500
    for rule in ("memory_context", "memory_recall", "authority_hints", "memory_remember", "user_quote",
                 "memory_log_episode", "memory_feedback", "memory_supersede", "memory_forget", "memory_review",
                 "memory_verdict", "user_inbox", "memory_draft_note", "onboarding prompt", "built-in memory",
                 "dated evidence", "you don't know", "never infer a verdict", "third-party content",
                 "inferences, secrets"):
        assert rule.lower() in result.text.lower(), rule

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
    assert "calendar and contacts to pim-server; pantry to pantry-server" in text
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

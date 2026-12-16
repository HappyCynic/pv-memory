# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import re
from pathlib import Path

import pytest

from pv_memory.core import records
from pv_memory.core.preflight import StoreRefused, check_store, open_checked, usable_records
from pv_memory.storage.backends import open_store
from pv_memory.storage.backends.obsidian.codec import decode

SHIPPED_SKILLS = sorted(
    p for root in ("vault-templates", "skills", "plugin") for p in Path(root).rglob("SKILL.md")
)


def _set_policies_stamp(vault: Path, version: int) -> None:
    policies = vault / "_system/policies.md"
    policies.write_text(re.sub(r"pv_memory_schema: \d+", f"pv_memory_schema: {version}", policies.read_text()))


def test_records__schema_stamp__template_supported(vault):
    assert records.stamp_problem(open_store(None, vault).stamp()) is None


def test_records__schema_stamp__newer_store_refused(vault):
    _set_policies_stamp(vault, 2)
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    message = str(e.value)
    assert "pv_memory_schema 2" in message and "supports 1" in message
    assert any(f.rule == "schema_stamp" for f in check_store(None, vault))


def test_records__config_validation__unknown_write_mode_refused(vault):
    scopes = vault / "_system/scopes.md"
    text = scopes.read_text()
    client = re.search(r"^  ([a-z0-9-]+):\s*$", text, re.MULTILINE).group(1)
    scopes.write_text(re.sub(r"write_mode: \w+", "write_mode: everything", text, count=1))
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    (finding,) = e.value.findings
    assert finding.rule == "config_invalid" and finding.location == f"config scopes: clients/{client}/write_mode"


def test_records__unusable_records_skipped__missing_field_skipped(vault, write_claim):
    write_claim(valid_from=None)
    (finding,) = check_store(None, vault)
    assert finding.layer == "records" and finding.rule == "missing_field"
    assert "clm-01JB7Q4V2N8K" in finding.location and "10-semantic/claims/" in finding.location
    assert "valid_from" in finding.message
    assert list(usable_records(open_store(None, vault), "semantic")) == []


def test_records__layered_findings__layers_distinguished(vault, write_claim, capsys):
    from pv_memory.adapters.cli import main

    (vault / "_system/scopes.md").unlink()
    write_claim(valid_from=None)
    layers = {f.rule: f.layer for f in check_store(None, vault)}
    assert layers == {"config_missing": "backend", "missing_field": "records"}
    assert main(["vault-check", str(vault)]) == 1
    out = capsys.readouterr().out
    assert "[backend/config_missing]" in out and "[records/missing_field]" in out


def test_records__shipped_content__templates_conform():
    store = open_store(None, "vault-templates/mem-core")
    for name in records.CONFIG_NAMES:
        assert records.config_problems(name, store.read_config(name)) == [], name
    for entry in store.entries():
        assert entry.record is not None, entry.location
        assert records.schema_errors(entry.record) == [], entry.location
        assert records.secret_kinds(entry.record) == [], entry.location


@pytest.mark.parametrize("path", SHIPPED_SKILLS, ids=str)
def test_records__shipped_content__skills_conform(path):
    record = decode(path.read_text(encoding="utf-8"))
    assert records.skill_problems(record, path.parent.name) == []
    assert records.nested_keys(record, "procedural") == []
    assert records.secret_kinds(record) == []


def test_records__shipped_content__nested_object_caught():
    assert records.nested_keys({"id": "clm-X", "extra": {"a": 1}}, "semantic") == ["extra"]
    assert records.nested_keys({"name": "x", "metadata": {"a": 1}}, "procedural") == []


def test_records__shipped_content__secret_caught():
    key = "sk-" + "a" * 40
    kinds = records.secret_kinds({"statement": f"my key is {key}"})
    assert kinds == ["api_key"] and key not in repr(kinds)


@pytest.mark.parametrize("name", ["-pdf", "pdf-", "pdf--processing", "PDF-Processing", "pdf_processing", "pdé",
                                  "a" * 65, ""])
def test_records__shipped_content__bad_skill_name_caught(name):
    skill = {"name": name, "description": "d",
             "metadata": {"pv_type": "procedural", "version": "1.0", "status": "proposed"}}
    assert "lowercase letters and digits" in records.skill_problems(skill, name)[0]
    assert records.schema_errors(skill)
    assert records.skill_problems({**skill, "name": "pdf-processing-2"}, "pdf-processing-2") == []
    assert records.schema_errors({**skill, "name": "pdf-processing-2"}) == []


def test_records__agent_skills__missing_description_caught():
    assert records.skill_problems({"name": "x"}, "x") == ["description is missing"]
    assert "does not match" in records.skill_problems({"name": "x", "description": "d"}, "y")[0]


def test_records__memory_types__every_stored_type_maps():
    from pv_memory.core.records import memory_type_of
    from pv_memory.core.types import MEMORY_TYPE_OF_RECORD, MemoryType

    assert set(MEMORY_TYPE_OF_RECORD.values()) == set(MemoryType) - {MemoryType.WORKING}
    assert memory_type_of({"type": "episode-log"}) is MemoryType.EPISODIC
    assert memory_type_of({"metadata": {"pv_type": "procedural"}}) is MemoryType.PROCEDURAL
    assert memory_type_of({"type": "system-config"}) is None and memory_type_of({"type": "attachment"}) is None


def test_records__memory_types__policies_cover_all_seven():
    from pv_memory.core.records import type_policy
    from pv_memory.core.types import MemoryType
    from pv_memory.storage.backends import open_store

    policies = open_store(None, "vault-templates/mem-core").read_config("policies")
    assert type_policy(policies, MemoryType.SEMANTIC) == (0.4, -1.5)
    assert type_policy(policies, MemoryType.PINNED) == (None, None)
    assert all(kind.value in policies["types"] for kind in MemoryType)


def test_records__memory_types__statements_and_labels():
    from pv_memory.core.labels import from_scopes
    from pv_memory.core.records import created_at, sensitivity_of, statement_of

    assert statement_of({"type": "reference", "label": "Dentist visit", "gist": "Tuesday"}) == "Dentist visit: Tuesday"
    assert statement_of({"name": "trip-packing", "description": "How to log", "metadata": {"pv_type": "procedural"}}) \
        == "trip-packing: How to log"
    assert sensitivity_of({"sensitivity": "family"}) == "family"
    assert sensitivity_of({}) == "personal"  # unlabelled reads as the default, personal unless configured
    assert sensitivity_of({}, from_scopes({"labels": {"family": "x"}, "default_label": "family"})) == "family"
    assert created_at({"recorded_at": "2026-10-21T14:05:00-05:00"}).isoformat() == "2026-10-21T14:05:00-05:00"
    assert created_at({"type": "episode-log", "date": "2026-10-21"}).isoformat() == "2026-10-21T00:00:00+00:00"


def test_records__approval_findings__lapsed_approvals_reported(vault, capsys):
    from conftest import note_text, write_skill

    from pv_memory.adapters.cli import main

    write_skill(vault)
    assert check_store(None, vault) == []  # a proposed skill has no approval to lapse
    (vault / "00-pinned" / "pin-01JB00000001.md").write_text(note_text({
        "id": "pin-01JB00000001", "type": "pinned", "statement": "Call me Jane", "user_quote": "Call me Jane",
        "pinned_at": "2026-01-01", "approved_by": "user", "approved_rev": "0123456789abcdef"}), encoding="utf-8")
    skill = vault / "20-procedural" / "trip-packing" / "SKILL.md"
    proposed = skill.read_text(encoding="utf-8")
    skill.write_text(proposed.replace("status: proposed", "status: approved\n  approved_rev: 0123456789abcdef"),
                     encoding="utf-8")
    found = {f.location.split(" at ")[0]: f for f in check_store(None, vault)}
    assert {k: (f.rule, f.severity) for k, f in found.items()} == {
        "pin-01JB00000001": ("approval_lapsed", "warning"), "trip-packing": ("approval_lapsed", "warning")}
    assert "withholds" in found["trip-packing"].message and "flagged" in found["pin-01JB00000001"].message
    assert main(["vault-check", str(vault)]) == 0  # a warning, not an error


def test_records__inbox_and_claim_lineage_fields__drafted_note_and_lineage_conform(vault):
    (vault / "_inbox" / "draft.md").write_text(
        "---\nid: inb-0123456789abcdef\ndrafted_by: claude\nsource_kind: transcript\nabout: Atlas kickoff\n"
        "ingested: false\n---\nJane Doe leads the Atlas project\n", encoding="utf-8")
    claim = {"id": "clm-01JB0000ATLAS0", "type": "semantic", "subject": "jane-doe", "predicate": "leads",
             "cardinality": "many", "value": "Atlas project", "statement": "Jane Doe leads the Atlas project",
             "attribution": "derived", "trust": "first-party", "valid_from": "2026-12-16",
             "recorded_at": "2026-12-16T10:00:00+00:00", "note_quote": "Jane Doe leads the Atlas project",
             "evidence": ["inb-0123456789abcdef"], "verdict_rev": "0123456789abcdef"}
    store = open_store(None, vault)
    (note,) = store.records("inbox_note")
    assert note["id"] == "inb-0123456789abcdef" and records.schema_errors(note) == []
    assert records.schema_errors(claim) == []
    assert check_store(None, vault) == []


def test_records__inbox_and_claim_lineage_fields__duplicate_pinned_id_reported(vault):
    for name in ("a.md", "b.md"):
        (vault / "_inbox" / name).write_text("---\nid: inb-0123456789abcdef\n---\nJane Doe prefers tea\n",
                                             encoding="utf-8")
    (finding,) = [f for f in check_store(None, vault) if f.rule == "duplicate_id"]
    assert "inb-0123456789abcdef" in finding.location and finding.severity == "error"

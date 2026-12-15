# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Sensitivity labels as deployment data: the scopes config's `labels` block (add-onboarding)."""
import re
from datetime import UTC, datetime

import pytest
from conftest import claim_text, memory_for

from pv_memory.core import recall
from pv_memory.core.preflight import StoreRefused, check_store, open_checked
from pv_memory.storage.backends import open_store

NOW = datetime(2026, 11, 13, 12, tzinfo=UTC)


def _scopes(vault, edit):
    path = vault / "_system" / "scopes.md"
    path.write_text(edit(path.read_text(encoding="utf-8")), encoding="utf-8")


def _claim(vault, name, **fields):
    (vault / "10-semantic" / "claims" / f"{name}.md").write_text(claim_text(**fields), encoding="utf-8")


def test_records__deployment_label_list__template_list_loads(vault):
    scopes = open_checked(None, vault).read_config("scopes")
    assert list(scopes["labels"]) == ["general", "personal", "family", "health", "finance", "work"]
    assert all(description.strip() for description in scopes["labels"].values())
    assert scopes["default_label"] == "personal"
    assert recall.Memory.labels(memory_for(vault)).default == "personal"


def test_records__deployment_label_list__deployment_adds_a_label(vault):
    _scopes(vault, lambda t: t.replace('  work: "', '  kids: "About the children."\n  work: "'))
    _claim(vault, "kids", id="clm-01JB0000KIDS", sensitivity="kids", statement="Sam starts school in September")
    open_checked(None, vault)
    assert [f for f in check_store(None, vault) if f.severity == "error"] == []


def test_records__deployment_label_list__undefined_read_label_refused(vault):
    _scopes(vault, lambda t: re.sub(r"(  gemini:\n(?:    .*\n)*?    read_labels: \[)", r"\1legal, ", t, count=1))
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    (finding,) = e.value.findings
    assert finding.rule == "config_invalid" and finding.location == "config scopes: clients/gemini/read_labels"
    assert "'legal'" in finding.message


def test_records__deployment_label_list__undefined_default_refused(vault):
    _scopes(vault, lambda t: t.replace("default_label: personal", "default_label: secret"))
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    assert e.value.findings[0].location == "config scopes: default_label"


def test_records__deployment_label_list__list_optional(vault):
    _scopes(vault, lambda t: re.sub(r"labels:\n(?:  .*\n)+default_label: personal\n", "", t))
    scopes = open_store(None, vault).read_config("scopes")
    assert "labels" not in scopes
    open_checked(None, vault)  # the six built-in labels apply
    assert recall.Memory.labels(memory_for(vault)).names == {"general", "personal", "family", "health", "finance",
                                                             "work"}


def test_records__undefined_record_labels_skipped__unknown_label_skipped(vault, capsys):
    from pv_memory.adapters.cli import main

    _claim(vault, "famly", id="clm-01JB000FAMLY", sensitivity="famly", statement="Jane works at Acme Corp")
    findings = [f for f in check_store(None, vault) if f.rule == "label_undefined"]
    assert len(findings) == 1 and findings[0].severity == "error" and "clm-01JB000FAMLY" in findings[0].location
    assert "'famly'" in findings[0].message and "define it" in findings[0].message
    assert main(["vault-check", str(vault)]) == 1
    memory = memory_for(vault)
    assert recall.recall(memory, "Where does Jane work?", client="claude", now=NOW).items == []


def test_recall__quarantine_and_scope_exclusion__undefined_label_unreadable(vault):
    _claim(vault, "legal", id="clm-01JB000LEGAL", sensitivity="legal", statement="Jane works at Acme Corp")
    memory = memory_for(vault)  # the template's claude reads every defined label; legal is none of them
    assert recall.recall(memory, "Where does Jane work?", client="claude", now=NOW).items == []
    assert recall.search(memory, "Where does Jane work?", client="claude").items == []
    got = recall.get(memory, "clm-01JB000LEGAL", client="claude", now=NOW)
    assert got["found"] is False and got["message"] == recall.NOT_FOUND


def test_recall__quarantine_and_scope_exclusion__unlabelled_item_uses_the_default(vault):
    _scopes(vault, lambda t: t.replace("default_label: personal", "default_label: family"))
    _scopes(vault, lambda t: re.sub(r"(  gemini:\n(?:    .*\n)*?    read_labels: )\[[^\]]*\]", r"\1[general, family]",
                                    t, count=1))
    _claim(vault, "plain", id="clm-01JB000PLAIN", sensitivity=None, statement="Jane works at Acme Corp")
    memory = memory_for(vault)
    found = recall.recall(memory, "Where does Jane work?", client="gemini", now=NOW)
    assert [i["id"] for i in found.items] == ["clm-01JB000PLAIN"]


def test_records__client_default_label__work_only_client_writes_work(vault):
    from conftest import memory_for

    from pv_memory.core import writes
    from pv_memory.storage.wal import Wal

    _scopes(vault, lambda t: t.replace("clients:\n", "clients:\n  claude-work:\n    write_mode: direct\n"
                                       "    may_write: [semantic]\n    read_labels: [general, work]\n"
                                       "    default_label: work\n    verdicts: false\n", 1))
    memory = memory_for(vault)
    memory.wal = Wal()
    out = writes.remember(memory, client="claude-work", client_ref="w1", claims=[{
        "statement": "Jane runs the Atlas project", "subject": "Jane Doe", "predicate": "runs", "value": "Atlas",
        "source_kind": "user_stated", "user_quote": "I run Atlas now"}], handle="h", now=NOW)
    record = memory.index.get(memory.store, out["items"][0]["id"]).item.record
    assert record["sensitivity"] == "work"
    found = recall.recall(memory, "Which project does Jane run?", client="claude-work", now=NOW)
    assert [i["id"] for i in found.items] == [record["id"]]
    other = writes.remember(memory, client="claude", client_ref="w2", claims=[{
        "statement": "Jane likes jazz", "subject": "Jane Doe", "predicate": "likes", "value": "jazz",
        "source_kind": "user_stated", "user_quote": "I love jazz"}], handle="h", now=NOW)
    assert memory.index.get(memory.store, other["items"][0]["id"]).item.record["sensitivity"] == "personal"


def test_records__client_default_label__unreadable_default_refused(vault):
    _scopes(vault, lambda t: t.replace("clients:\n", "clients:\n  claude-work:\n    write_mode: direct\n"
                                       "    may_write: [semantic]\n    read_labels: [general, work]\n"
                                       "    default_label: personal\n    verdicts: false\n", 1))
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    assert e.value.findings[0].location == "config scopes: clients/claude-work/default_label"

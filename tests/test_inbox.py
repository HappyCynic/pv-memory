# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Inbox notes (spec: inbox). Synthetic notes only."""
import pytest
from conftest import write_skill
from test_configuration import NOW, Deployment

from pv_memory.core import recall
from pv_memory.storage.backends import open_store
from pv_memory.storage.backends.obsidian.codec import inbox_id


def _note(vault, name: str, text: str):
    path = vault / "_inbox" / name
    path.write_text(text, encoding="utf-8")
    return path


def test_inbox__inbox_notes_read__plain_note_read(vault):
    _note(vault, "tea.md", "Jane Doe prefers tea\n")
    (note,) = open_store(None, vault).records("inbox_note")
    assert note["body"] == "Jane Doe prefers tea\n" and not note.get("ingested")
    assert note["id"] == inbox_id("_inbox/tea.md") and note["id"].startswith("inb-")
    (again,) = open_store(None, vault).records("inbox_note")
    assert again["id"] == note["id"]


def test_inbox__inbox_notes_read__readme_and_files_excluded(vault):
    assert (vault / "_inbox" / "README.md").is_file()
    (vault / "_inbox" / "scan.pdf").write_bytes(b"%PDF-1.4 synthetic")
    _note(vault, "tea.md", "Jane Doe prefers tea\n")
    notes = list(open_store(None, vault).records("inbox_note"))
    assert [n["id"] for n in notes] == [inbox_id("_inbox/tea.md")]


# Pending notes reviewed (and their place in the queue)


@pytest.fixture
def dep(tmp_path, vault, monkeypatch):
    return Deployment(tmp_path, vault, monkeypatch)


def _inbox(dep, kinds=("inbox",), client="claude"):
    return recall.review(dep.memory, client=client, kinds=list(kinds), limit=10)["items"]


def test_inbox__pending_notes_reviewed__pending_note_listed(dep):
    _note(dep.vault, "tea.md", "Jane Doe prefers tea\n")
    _note(dep.vault, "done.md", "---\ningested: true\n---\nJane Doe lives in Springfield\n")
    dep.reopen()
    (item,) = _inbox(dep)
    assert item["id"] == inbox_id("_inbox/tea.md") and item["kind"] == "inbox"
    assert item["statement"] == "Jane Doe prefers tea" and item["rev"]
    assert item["verdicts"] == ["approve", "reject", "skip"]


def test_inbox__pending_notes_reviewed__label_limits_the_queue(dep):
    before = recall.context(dep.memory, client="chatgpt", now=NOW).to_dict()["pending_review"]
    _note(dep.vault, "knee.md", "---\nsensitivity: health\n---\nJane Doe's knee is healing\n")
    dep.reopen()
    assert _inbox(dep, client="chatgpt") == []  # chatgpt's scope does not read health
    assert recall.context(dep.memory, client="chatgpt", now=NOW).to_dict()["pending_review"] == before
    assert [i["kind"] for i in _inbox(dep, client="claude")] == ["inbox"]


def test_recall__inbox_notes_in_the_review_queue__inbox_notes_after_configuration_proposals(dep):
    _note(dep.vault, "tea.md", "Jane Doe prefers tea\n")
    write_skill(dep.vault)  # the templates ship no skill, so add a proposed one
    dep.reopen()
    dep.propose()
    kinds = [i["kind"] for i in recall.review(dep.memory, client="claude", limit=10)["items"]]
    assert kinds == ["config_change", "inbox", "skill_proposal"]


def test_recall__inbox_notes_in_the_review_queue__counted_in_pending_review(dep):
    before = recall.context(dep.memory, client="claude", now=NOW).to_dict()["pending_review"]
    _note(dep.vault, "tea.md", "Jane Doe prefers tea\n")
    dep.reopen()
    assert recall.context(dep.memory, client="claude", now=NOW).to_dict()["pending_review"] == before + 1


# Verdict settles the note

def _pending(dep, name="tea.md", text="Jane Doe prefers tea\n"):
    _note(dep.vault, name, text)
    dep.reopen()
    (item,) = _inbox(dep)
    return item


def test_inbox__verdict_settles_the_note__approved_note_marked_ingested(dep):
    item = _pending(dep)
    assert dep.verdict(item)["status"] == "pending_commit"
    assert _inbox(dep) == []  # read-your-writes: settled before the flush
    dep.flush()
    text = (dep.vault / "_inbox" / "tea.md").read_text(encoding="utf-8")
    assert "ingested: true" in text and text.endswith("---\nJane Doe prefers tea\n")
    dep.reopen()
    assert _inbox(dep) == []


def test_inbox__verdict_settles_the_note__edited_notes_old_revision_refused(dep):
    item = _pending(dep)
    _note(dep.vault, "tea.md", "Jane Doe prefers green tea\n")
    dep.reopen()
    refused = dep.verdict(item)
    assert refused["rule"] == "stale_revision"
    (again,) = _inbox(dep)
    assert again["statement"] == "Jane Doe prefers green tea" and again["rev"] != item["rev"]


def test_inbox__verdict_settles_the_note__skip_leaves_it_pending(dep):
    item = _pending(dep)
    assert dep.verdict(item, "skip")["status"] == "pending"
    dep.flush()
    dep.reopen()
    assert [i["id"] for i in _inbox(dep)] == [item["id"]]


# Inbox claims quote a pending note

def _inbox_claim(quote, statement="Jane Doe prefers tea"):
    return {"statement": statement, "subject": "jane-doe", "predicate": "prefers_drink", "value": "tea",
            "source_kind": "user_inbox", "user_quote": quote}


def _remember(dep, claim, client="claude", ref="r1"):
    from pv_memory.core import writes

    return writes.remember(dep.memory, client=client, client_ref=ref, claims=[claim], handle=f"ctx-{client}",
                           now=NOW)["items"][0]


def test_inbox__inbox_claims_quote_a_pending_note__quote_from_a_pending_note_accepted(dep):
    _pending(dep, text="Shopping thoughts.\nJane Doe prefers tea\n")
    item = _remember(dep, _inbox_claim("  Jane Doe prefers tea "))
    assert item["status"] == "pending_commit" and item.get("refused") is None
    (op,) = dep.wal.ops()
    assert op.record["trust"] == "first-party" and op.record["type"] == "semantic"


def test_inbox__inbox_claims_quote_a_pending_note__quote_not_in_the_inbox_refused(dep):
    _note(dep.vault, "done.md", "---\ningested: true\n---\nJane Doe prefers coffee\n")
    _pending(dep)
    for quote in ("Jane Doe prefers cocoa", "Jane Doe prefers coffee"):  # in no note; only in an ingested one
        refused = _remember(dep, _inbox_claim(quote), ref=quote)
        assert refused["rule"] == "inbox_quote_found" and "memory_review" in refused["allowed"]
        assert "Do not label your own inferences" in refused["instruction"]
    assert dep.wal.ops() == []


# Triage follows scope (no client is special-cased by name)

def test_inbox__triage_follows_scope__any_permitted_client_triages(dep):
    item = _pending(dep)
    (shown,) = _inbox(dep, client="chatgpt")  # a direct-write client that may record verdicts
    assert shown["verdicts"] == ["approve", "reject", "skip"]
    assert _remember(dep, _inbox_claim("Jane Doe prefers tea"), client="chatgpt")["status"] == "pending_commit"
    assert dep.verdict(shown, client="chatgpt")["status"] == "pending_commit"
    dep.flush()
    dep.reopen()
    assert _inbox(dep) == [] and item["id"] == shown["id"]
    assert any(c["statement"] == "Jane Doe prefers tea" for c in dep.store.records("semantic"))


def test_inbox__triage_follows_scope__read_only_client_sees_but_cannot_triage(dep):
    scopes = dep.vault / "_system" / "scopes.md"
    text = scopes.read_text(encoding="utf-8")
    start = text.index("  gemini:")
    scopes.write_text(text[:start] + text[start:].replace("write_mode: direct", "write_mode: none", 1),
                      encoding="utf-8")
    _pending(dep)
    (shown,) = _inbox(dep, client="gemini")
    assert shown["verdicts"] == []
    refused = _remember(dep, _inbox_claim("Jane Doe prefers tea"), client="gemini")
    assert refused["rule"] == "scope_allows" and dep.wal.ops() == []
    assert dep.verdict(shown, client="gemini")["rule"] == "scope_allows"


def test_inbox__triage_follows_scope__quarantined_clients_inbox_claims_wait_for_review(dep):
    _pending(dep, text="---\nsensitivity: general\n---\nJane Doe prefers tea\n")
    item = _remember(dep, _inbox_claim("Jane Doe prefers tea"), client="muse")
    assert item["status"] == "pending_commit"
    (op,) = dep.wal.ops()
    assert op.record["type"] == "quarantine"

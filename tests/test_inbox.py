# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Inbox notes (spec: inbox). Synthetic notes only."""
from datetime import timedelta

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
    assert not (dep.vault / "_inbox" / "tea.md").exists()  # archived out of the inbox
    text = next((dep.vault / "_inbox" / "_settled").rglob("tea.md")).read_text(encoding="utf-8")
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
    op, cite = dep.wal.ops()
    assert op.record["trust"] == "first-party" and op.record["type"] == "semantic"
    assert cite.record_id == op.record["evidence"][0] and cite.fields == ("ingested",)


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


# Drafted notes (add-drafted-inbox-notes)

DRAFT = "Jane Doe prefers tea\nJane Doe leads the Atlas project\n"


def _draft(dep, body=DRAFT, client="claude", ref="d1", **extra):
    from pv_memory.core import writes

    return writes.draft_note(dep.memory, client=client, client_ref=ref, body=body, source_kind="transcript",
                             about="Atlas kickoff with Acme Corp", handle=f"ctx-{client}", now=NOW, **extra)


def _settle(dep):
    dep.flush()
    dep.reopen()


def _drafted(dep):
    """A drafted note filed and flushed to the vault; returns its id."""
    note_id = _draft(dep)["id"]
    _settle(dep)
    return note_id


def _atlas(quote="Jane Doe leads the Atlas project"):
    return {"statement": "Jane Doe leads the Atlas project", "subject": "jane-doe", "predicate": "leads",
            "value": "Atlas project", "cardinality": "many", "source_kind": "user_inbox", "user_quote": quote}


def _claims(dep):
    return {c["statement"]: c for c in dep.store.records("semantic") if c.get("evidence")}


def test_inbox__drafted_notes__draft_filed_no_claim(dep):
    receipt = _draft(dep)
    assert receipt["id"].startswith("inb-") and receipt["status"] == "pending_commit"
    (item,) = _inbox(dep)  # read-your-writes
    assert (item["id"], item["drafted_by"], item["about"]) == (receipt["id"], "claude", "Atlas kickoff with Acme Corp")
    assert [op.record["type"] for op in dep.wal.ops()] == ["inbox_note"]
    _settle(dep)
    (note,) = dep.store.records("inbox_note")
    assert note["id"] == receipt["id"] and note["drafted_by"] == "claude" and note["body"] == DRAFT
    text = (dep.vault / "_inbox" / f"{receipt['id']}.md").read_text(encoding="utf-8")
    assert "type:" not in text and f"id: {receipt['id']}" in text  # looks like any note; its id pinned


def test_inbox__drafted_notes__draft_outside_scope_refused(dep):
    refused = _draft(dep, client="chatgpt")  # the template's chatgpt may not draft
    assert refused["rule"] == "scope_allows" and "inbox_draft" not in refused["allowed"]
    assert dep.wal.ops() == []


def test_inbox__drafted_notes__draft_with_a_secret_refused(dep):
    refused = _draft(dep, body="Jane Doe's API key is sk-ant-api03-" + "x" * 40 + "\n")
    assert refused["rule"] == "no_secret" and dep.wal.ops() == []


def test_inbox__drafted_notes__hand_pasted_draft_recognised(dep):
    _note(dep.vault, "pasted.md", "---\ndrafted_by: meeting-tool\nsource_kind: transcript\n---\n" + DRAFT)
    dep.reopen()
    (item,) = _inbox(dep)
    assert item["drafted_by"] == "meeting-tool"
    assert _remember(dep, _atlas())["route"] == "held"


def test_inbox__drafted_claims_held__claim_from_a_drafted_note_held(dep):
    note_id = _drafted(dep)
    item = _remember(dep, _atlas())
    assert item["route"] == "held" and "approves the drafted note" in item["message"]
    record = dep.memory.index.get(dep.memory.store, item["id"]).item.record
    assert record["note_quote"] == "Jane Doe leads the Atlas project" and "user_quote" not in record
    assert (record["attribution"], record["trust"], record["ratification"]) == ("derived", "client-inferred", "pending")
    assert record["evidence"] == [note_id]
    found = recall.recall(dep.memory, "Which project does Jane Doe lead?", client="claude", now=NOW)
    assert item["id"] not in [i["id"] for i in found.to_dict()["items"]]


def test_inbox__drafted_claims_held__user_written_note_wins(dep):
    note_id = _drafted(dep)
    _note(dep.vault, "mine.md", "Jane Doe leads the Atlas project\n")
    dep.reopen()
    item = _remember(dep, _atlas())
    assert item["route"] == "semantic"
    record = dep.memory.index.get(dep.memory.store, item["id"]).item.record
    assert record["user_quote"] and record["attribution"] == "user-stated"
    assert set(record["evidence"]) == {note_id, inbox_id("_inbox/mine.md")}


def test_inbox__note_lineage__claim_cites_its_note(dep):
    _pending(dep)
    item = _remember(dep, _inbox_claim("Jane Doe prefers tea"))
    note_id = inbox_id("_inbox/tea.md")
    assert dep.memory.index.get(dep.memory.store, item["id"]).item.record["evidence"] == [note_id]
    _settle(dep)
    text = (dep.vault / "_inbox" / "tea.md").read_text(encoding="utf-8")
    assert f"id: {note_id}" in text and "ingested: false" in text and text.endswith("Jane Doe prefers tea\n")


def test_inbox__note_lineage__moved_note_keeps_its_id(dep):
    _pending(dep)
    _remember(dep, _inbox_claim("Jane Doe prefers tea"))
    _settle(dep)
    (dep.vault / "_inbox" / "tea.md").rename(dep.vault / "_inbox" / "renamed.md")
    dep.reopen()
    (item,) = _inbox(dep)
    assert item["id"] == inbox_id("_inbox/tea.md") and [c["status"] for c in item["claims"]] == ["live"]


def test_inbox__review_revision__pinning_the_id_keeps_the_revision(dep):
    shown = _pending(dep)
    _remember(dep, _inbox_claim("Jane Doe prefers tea"))
    _settle(dep)  # the note now carries its pinned id and `ingested: false`
    assert "id: inb-" in (dep.vault / "_inbox" / "tea.md").read_text(encoding="utf-8")
    assert dep.verdict(shown)["status"] == "pending_commit"


def test_inbox__approval_settles_the_notes_claims__approval_ratifies_drafted_claims(dep):
    _drafted(dep)
    tea = _remember(dep, _inbox_claim("Jane Doe prefers tea"), ref="r1")
    atlas = _remember(dep, _atlas(), ref="r2")
    (item,) = _inbox(dep)
    assert dep.verdict(item)["status"] == "pending_commit"
    _settle(dep)
    claims = _claims(dep)
    for claim, receipt in ((claims["Jane Doe prefers tea"], tea), (claims["Jane Doe leads the Atlas project"], atlas)):
        assert claim["id"] == receipt["id"] and "ratification" not in claim
        assert (claim["trust"], claim["attribution"], claim["verdict_rev"]) == ("first-party", "derived", item["rev"])
    found = recall.recall(dep.memory, "Which project does Jane Doe lead?", client="claude", now=NOW).to_dict()
    assert atlas["id"] in [i["id"] for i in found["items"]]
    assert list((dep.vault / "_inbox").glob("inb-*.md")) == []  # archived


def test_inbox__approval_settles_the_notes_claims__removed_lines_claim_rejected(dep):
    note_id = _drafted(dep)
    _remember(dep, _inbox_claim("Jane Doe prefers tea"), ref="r1")
    _remember(dep, _atlas(), ref="r2")
    _settle(dep)
    path = dep.vault / "_inbox" / f"{note_id}.md"
    path.write_text(path.read_text(encoding="utf-8").replace("Jane Doe leads the Atlas project\n", ""),
                    encoding="utf-8")  # the user deletes a line before approving
    dep.reopen()
    (item,) = _inbox(dep)
    assert {c["statement"]: c["status"] for c in item["claims"]} == {
        "Jane Doe prefers tea": "held", "Jane Doe leads the Atlas project": "no_longer_in_note"}
    dep.verdict(item)
    _settle(dep)
    claims = _claims(dep)
    assert "ratification" not in claims["Jane Doe prefers tea"]
    assert claims["Jane Doe leads the Atlas project"]["ratification"] == "rejected"
    found = recall.recall(dep.memory, "Which project does Jane Doe lead?", client="claude", now=NOW).to_dict()
    assert claims["Jane Doe leads the Atlas project"]["id"] not in [i["id"] for i in found["items"]]


def test_inbox__rejection_retracts_the_notes_claims__reject_retracts_user_written_claims(dep):
    from pv_memory.core import writes

    old = writes.remember(dep.memory, client="claude", client_ref="old", handle="ctx-claude", now=NOW - timedelta(days=30),
                          claims=[{"statement": "Jane Doe prefers coffee", "subject": "jane-doe",
                                   "predicate": "prefers_drink", "value": "coffee", "cardinality": "one",
                                   "valid_from": "2026-11-01", "source_kind": "user_stated",
                                   "user_quote": "I prefer coffee"}])["items"][0]
    _settle(dep)
    _pending(dep)
    new = _remember(dep, {**_inbox_claim("Jane Doe prefers tea"), "cardinality": "one"})
    assert new["superseded"] == [old["id"]]
    _settle(dep)
    (item,) = _inbox(dep)
    dep.verdict(item, "reject")
    _settle(dep)
    by_id = {c["id"]: c for c in dep.store.records("semantic")}
    assert by_id[new["id"]]["ratification"] == "rejected"
    assert "superseded_by" not in by_id[old["id"]] and "valid_to" not in by_id[old["id"]]
    found = recall.recall(dep.memory, "What does Jane Doe prefer to drink?", client="claude", now=NOW).to_dict()
    assert [i["id"] for i in found["items"] if i["type"] == "semantic"][:1] == [old["id"]]


# Review and lineage for inbox claims (recall)

def test_recall__inbox_review_lists_recorded_claims__claims_listed_under_their_note(dep):
    note_id = _drafted(dep)
    _remember(dep, _inbox_claim("Jane Doe prefers tea"), ref="r1")
    _remember(dep, _atlas(), ref="r2")
    _settle(dep)
    path = dep.vault / "_inbox" / f"{note_id}.md"
    path.write_text(path.read_text(encoding="utf-8").replace("Jane Doe leads the Atlas project\n", ""),
                    encoding="utf-8")
    dep.reopen()
    items = recall.review(dep.memory, client="claude", limit=10)["items"]
    assert [i["kind"] for i in items] == ["inbox"]  # neither held claim is a separate override item
    assert sorted(c["status"] for c in items[0]["claims"]) == ["held", "no_longer_in_note"]


def test_recall__lineage_names_the_inbox_note__drafted_claims_lineage(dep):
    note_id = _drafted(dep)
    atlas = _remember(dep, _atlas())
    (item,) = _inbox(dep)
    dep.verdict(item)
    _settle(dep)
    why = recall.why(dep.memory, atlas["id"])
    assert why["evidence"] == [{"note": note_id, "about": "Atlas kickoff with Acme Corp", "drafted_by": "claude",
                                "ingested": True}]
    assert why["note_quote"] == "Jane Doe leads the Atlas project"
    assert "drafted by claude" in why["user_quote"]["unknown"]


# Tool contract: memory_draft_note

def test_tool_contract__draft_note_tool__repeated_client_ref_returns_first_receipt(dep):
    first = _draft(dep, ref="same")
    assert _draft(dep, body="Something else\n", ref="same") == first
    assert len(dep.wal.ops()) == 1


def test_inbox__verdict_settles_the_note__drafted_and_settled_in_one_flush_archived(dep):
    receipt = _draft(dep)
    (item,) = _inbox(dep)
    dep.verdict(item, "reject")
    _settle(dep)
    assert not (dep.vault / "_inbox" / f"{receipt['id']}.md").exists()
    assert list((dep.vault / "_inbox" / "_settled").rglob(f"{receipt['id']}.md"))


# Drafted notes carry references (add-references)

KICKOFF = {"domain": "calendar", "external_id": "evt-kickoff-1", "label": "Atlas kickoff with Acme Corp"}


def test_inbox__drafted_notes_carry_references__claim_inherits_the_notes_references(dep):
    receipt = _draft(dep, references=[KICKOFF])
    (ref_id,) = receipt["references"]
    _settle(dep)
    assert (dep.vault / "30-references" / "calendar" / f"{ref_id}.md").exists()
    (ref,) = dep.store.records("reference")
    assert (ref["external_id"], ref["authority"]) == ("evt-kickoff-1", "pim-server")
    item = _remember(dep, _atlas())
    assert item["route"] == "held" and item["references"] == [ref_id]
    record = dep.memory.index.get(dep.memory.store, item["id"]).item.record
    assert record["references"] == [ref_id] and len(list(dep.store.records("reference"))) == 1


def test_inbox__drafted_notes_carry_references__draft_citing_a_domain_not_allowed_refused(dep):
    receipt = _draft(dep, references=[{**KICKOFF, "domain": "recipes"}])
    assert receipt["refused"] is True and receipt["rule"] == "references_allowed"
    assert "calendar" in receipt["allowed"] and dep.wal.ops() == []


def test_inbox__drafted_notes_carry_references__references_count_in_the_review_revision(dep):
    _draft(dep, references=[KICKOFF])
    _settle(dep)
    (before,) = _inbox(dep)
    (path,) = [p for p in (dep.vault / "_inbox").glob("*.md") if p.name != "README.md"]
    text = path.read_text(encoding="utf-8")
    assert "references:" in text
    path.write_text("\n".join(line for line in text.splitlines() if not line.startswith("references:")) + "\n",
                    encoding="utf-8")
    dep.reopen()
    (after,) = _inbox(dep)
    assert after["id"] == before["id"] and after["rev"] != before["rev"]


def test_recall__reference_labels_in_review__drafted_note_lists_what_it_cites(dep):
    receipt = _draft(dep, references=[KICKOFF])
    (ref_id,) = receipt["references"]
    (item,) = _inbox(dep)
    assert item["references"] == [{"id": ref_id, "domain": "calendar", "label": "Atlas kickoff with Acme Corp"}]
    assert "evt-kickoff-1" not in repr(item)
    plain = _draft(dep, body="Jane Doe prefers coffee\n", ref="d2")
    assert all("references" not in i for i in _inbox(dep) if i["id"] == plain["id"])

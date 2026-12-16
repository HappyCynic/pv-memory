# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The obsidian backend's write half in git and encrypted modes: one commit per changeset, with trailers, pushed."""
import subprocess

import pytest
from conftest import CLAIM_ID, claim_text

from pv_memory.storage.backends.obsidian import fit
from pv_memory.storage.backends.obsidian.codec import encode
from pv_memory.storage.port import Changeset, Create, Edit

CLAIM_PATH = "10-semantic/claims/jane-doe--works_at--4V2N8K.md"
TRAILERS = (("Op-Ids", "wal-01JB0000000000000000000001"), ("Refs", "ctx-abc"), ("On-Behalf-Of", "Jane Doe"),
            ("Client", "claude"), ("Scope", "sc-claude"))
NEW = {"id": "clm-01JB7T2K9Q4M2X", "type": "semantic", "subject": "jane-doe", "predicate": "lives_in",
       "cardinality": "one", "value": "Shelbyville", "statement": "Jane lives in Shelbyville",
       "attribution": "user-stated", "trust": "first-party", "valid_from": "2026-10-01",
       "recorded_at": "2026-11-20T15:00:00+00:00"}


def remote_git(tmp_path, *args: str) -> str:
    return subprocess.run(["git", "--git-dir", str(tmp_path / "remote.git"), *args], check=True, capture_output=True,
                          text=True).stdout


def changeset(*creates, edits=()) -> Changeset:
    return Changeset(tuple(Create(c) for c in creates), tuple(edits), message="pv-memory: 1 op (1 remember) from claude",
                     trailers=TRAILERS)


def test_obsidian__commits_in_git_modes__commit_with_trailers_pushed(synced_vault, tmp_path):
    sv = synced_vault("git", {CLAIM_PATH: claim_text()})
    store = sv.store()
    before = remote_git(tmp_path, "rev-parse", "main").strip()
    applied = store.apply(changeset(NEW))
    assert applied.commit and not applied.stale and set(applied.revisions) == {NEW["id"]}
    log = remote_git(tmp_path, "log", "--format=%H", f"{before}..main").split()
    assert log == [applied.commit]
    message = remote_git(tmp_path, "log", "-1", "--format=%B", "main")
    for key, value in TRAILERS:
        assert f"{key}: {value}" in message
    shown = remote_git(tmp_path, "show", "main:10-semantic/claims/jane-doe--lives_in--9Q4M2X.md")
    assert shown == encode(NEW)


def test_obsidian__commits_in_git_modes__remote_moved(synced_vault, tmp_path):
    sv = synced_vault("git", {CLAIM_PATH: claim_text()})
    store = sv.store()
    pull = store._before_write

    def device_pushes_meanwhile():
        pull()
        sv.write("00-pinned/README.md", "Edited on the phone.\n")
        sv.push("phone edit")

    store._before_write = device_pushes_meanwhile
    applied = store.apply(changeset(NEW))
    assert applied.commit and not applied.stale
    assert remote_git(tmp_path, "show", "main:00-pinned/README.md") == "Edited on the phone.\n"
    assert remote_git(tmp_path, "show", "main:10-semantic/claims/jane-doe--lives_in--9Q4M2X.md") == encode(NEW)


def test_obsidian__commits_in_git_modes__same_file_changed_reported_stale(synced_vault, tmp_path):
    sv = synced_vault("git", {CLAIM_PATH: claim_text()})
    store = sv.store()
    store.fetch()
    _, rev = store.get(CLAIM_ID)
    pull = store._before_write

    def device_edits_the_claim():
        pull()
        sv.write(CLAIM_PATH, claim_text("Jane works at Acme Corp, in Springfield.\n"))
        sv.push("phone edit")

    store._before_write = device_edits_the_claim
    applied = store.apply(changeset(edits=(Edit(CLAIM_ID, {"superseded_by": "clm-01JB0000NEWW"}, rev),)))
    assert applied.stale == (CLAIM_ID,) and applied.commit is None
    assert "superseded_by" not in remote_git(tmp_path, "show", f"main:{CLAIM_PATH}")
    status = subprocess.run(["git", "-C", str(sv.root), "status", "--porcelain"], capture_output=True, text=True,
                            check=True)
    assert not status.stdout


def test_obsidian__encrypted_writes__fit_reads_what_the_flusher_wrote(synced_vault, tmp_path):
    sv = synced_vault("encrypted", {CLAIM_PATH: claim_text()})
    store = sv.store()
    store.fetch()
    applied = store.apply(changeset(NEW))
    assert applied.commit and not applied.stale
    tree = remote_git(tmp_path, "ls-tree", "-r", "--name-only", "main").split()
    decrypted = {fit.decrypt_path(sv.password, path): path for path in tree}
    (created,) = [p for p in decrypted if p.startswith("10-semantic/claims/") and NEW["id"] in p]
    assert created == f"10-semantic/claims/{NEW['id']}.md" and "jane" not in created and "lives_in" not in created
    blob = subprocess.run(["git", "--git-dir", str(tmp_path / "remote.git"), "show", f"main:{decrypted[created]}"],
                          check=True, capture_output=True).stdout
    assert fit.decrypt_content(sv.password, blob).decode("utf-8") == encode(NEW)
    assert store.get(NEW["id"])[0]["value"] == "Shelbyville"
    assert store.fetch() == []  # the clone already holds the pushed commit


# Settled inbox notes archived (add-drafted-inbox-notes)

def _settle_note(store, record_id):
    _, rev = store.get(record_id)
    return store.apply(changeset(edits=(Edit(record_id, {"ingested": True}, rev),)))


def test_storage_port__settled_inbox_notes_archived__settled_note_moved_to_the_archive(synced_vault):
    sv = synced_vault("files", {"_inbox/tea.md": "Jane Doe prefers tea\n"})
    store = sv.store()
    (note,) = store.records("inbox_note")
    applied = _settle_note(store, note["id"])
    assert note["id"] in applied.revisions and not applied.stale and not applied.lost
    assert not (sv.root / "_inbox" / "tea.md").exists()
    (moved,) = (sv.root / "_inbox" / "_settled").rglob("tea.md")
    text = moved.read_text(encoding="utf-8")
    assert f"id: {note['id']}" in text and "ingested: true" in text and text.endswith("Jane Doe prefers tea\n")
    assert store.get(note["id"])[0]["ingested"] is True


@pytest.mark.parametrize("mode", ["encrypted", "git"])
def test_storage_port__settled_inbox_notes_archived__move_committed_in_encrypted_mode(synced_vault, tmp_path, mode):
    sv = synced_vault(mode, {"_inbox/tea.md": "Jane Doe prefers tea\n", CLAIM_PATH: claim_text()})
    store = sv.store()
    store.fetch()
    (note,) = store.records("inbox_note")
    applied = _settle_note(store, note["id"])
    assert applied.commit and not applied.stale
    listed = remote_git(tmp_path, "ls-tree", "-r", "--name-only", "main").split("\n")
    tree = {fit.decrypt_path(sv.password, p) if mode == "encrypted" else p for p in listed if p}
    assert "_inbox/tea.md" not in tree
    assert any(p.startswith("_inbox/_settled/") and p.endswith("/tea.md") for p in tree)
    assert store.fetch() == []  # the clone already holds the pushed commit
    assert store.get(note["id"])[0]["ingested"] is True


def test_storage_port__settled_inbox_notes_archived__moved_note_is_not_a_deletion(synced_vault):
    sv = synced_vault("git", {"_inbox/tea.md": "---\nid: inb-0123456789abcdef\n---\nJane Doe prefers tea\n"})
    store = sv.store()
    cursor = store.changes(None).cursor
    sv.delete("_inbox/tea.md")
    sv.write("_inbox/later/tea.md", "---\nid: inb-0123456789abcdef\n---\nJane Doe prefers tea\n")
    sv.push("move a note")
    store.fetch()
    changes = store.changes(cursor).changes
    assert [(c.record_id, c.deleted) for c in changes] == [("inb-0123456789abcdef", False)]

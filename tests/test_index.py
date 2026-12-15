# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The search index: rebuildable from the port, kept current by the change feed, never holding secrets."""
import logging

import pytest
from conftest import CLAIM_ID, claim_text

from pv_memory.core import indexing
from pv_memory.core.sync import Watch
from pv_memory.jobs import watcher
from pv_memory.storage.backends.obsidian import SYNC_MODES
from pv_memory.storage.index import FakeEmbedder, Index

OLD = "10-semantic/claims/jane-doe--works_at--4V2N8K.md"
NEW_ID = "clm-01JB9X7Q3R5T"
NEW = "10-semantic/claims/jane-doe--works_at--7Q3R5T.md"
OTHER = "10-semantic/claims/jane-doe--lives_in--8M2P4Q.md"


def _snapshot(index: Index, store: str) -> dict:
    return {i.item.record_id: (i.item.revision, i.item.valid_from, i.item.valid_to, i.item.edges)
            for i in index.items(store)}


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_index__rebuildable__rebuild_matches_incremental(sync, synced_vault):
    vault = synced_vault(sync, {OLD: claim_text(), OTHER: claim_text(
        "Jane lives in Springfield.\n", id="clm-01JB8M2P4QZZ", predicate="lives_in", value="Springfield",
        statement="Jane lives in Springfield")})
    store = vault.store()
    store.fetch()
    incremental = Index(embedder=FakeEmbedder())
    indexing.update(incremental, "mem-core", store)

    # Jane changes jobs: a new claim supersedes the old one, and the other claim is deleted.
    vault.write(OLD, claim_text(valid_to="2026-11-01", superseded_by=NEW_ID))
    vault.write(NEW, claim_text("Jane works at Globex.\n", id=NEW_ID, value="Globex",
                                statement="Jane works at Globex", valid_from="2026-11-01"))
    vault.delete(OTHER)
    vault.push()
    store.fetch()
    assert indexing.update(incremental, "mem-core", store).skipped == []

    rebuilt = Index(embedder=FakeEmbedder())
    indexing.rebuild(rebuilt, "mem-core", store)
    expected = _snapshot(incremental, "mem-core")
    assert expected == _snapshot(rebuilt, "mem-core")
    assert set(expected) == {CLAIM_ID, NEW_ID}
    assert expected[CLAIM_ID][2] == "2026-11-01"
    assert ("superseded_by", NEW_ID) in expected[CLAIM_ID][3] and ("subject", "jane-doe") in expected[NEW_ID][3]
    assert rebuilt.match("mem-core", "Globex") == [NEW_ID]
    assert rebuilt.nearest("mem-core", rebuilt.get("mem-core", NEW_ID).item.text, limit=1) == [NEW_ID]


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_index__change_feed_indexing__user_edit_indexed(sync, synced_vault):
    vault = synced_vault(sync, {OLD: claim_text()})
    watch = Watch(None, [vault.root], Index())
    watcher.poll(watch)
    before = watch.index.get("server", CLAIM_ID)
    assert before is not None and before.authored_by == "rebuild"

    vault.write(OLD, claim_text("Jane works at Acme Corp.\n\nShe leads the platform team.\n"))
    vault.push()
    watcher.poll(watch)
    after = watch.index.get("server", CLAIM_ID)
    assert after is not None and after.authored_by == "user"
    assert after.item.revision != before.item.revision and "platform team" in after.item.text


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_index__secrets_never_indexed__key_in_a_user_edit(sync, synced_vault, caplog):
    key = "sk-" + "A1b2C3d4E5" * 4
    vault = synced_vault(sync, {OLD: claim_text()})
    watch = Watch(None, [vault.root], Index())
    watcher.poll(watch)
    assert watch.index.get("server", CLAIM_ID) is not None

    vault.write(OLD, claim_text(f"Jane's deploy key is {key}\n"))
    vault.push()
    with caplog.at_level(logging.WARNING, logger="pv_memory.watcher"):
        watcher.poll(watch)
    assert watch.index.get("server", CLAIM_ID) is None
    assert watch.index.match("server", "deploy") == []
    (warning,) = [r.getMessage() for r in caplog.records if "left" in r.getMessage()]
    assert CLAIM_ID in warning and "secret" in warning and key not in warning


def test_index__rebuildable__old_schema_dropped(tmp_path):
    path = tmp_path / "index.sqlite"
    old = Index(path)
    old.set_cursor("mem-core", "abc123")
    old.db.execute("PRAGMA user_version = 1")
    old.db.commit()
    old.close()
    reopened = Index(path)
    assert reopened.cursor("mem-core") is None  # no cursor, so the next pass rebuilds the store in full


SKILL = "20-procedural/boat-checklist/SKILL.md"
SKILL_TEXT = ("---\nname: boat-checklist\ndescription: How to prepare the sailboat\nmetadata:\n  pv_type: procedural\n"
              "  version: '1.0'\n  status: proposed\n---\n1. Check the bilge pump.\n")


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_index__skills_keyed_by_name__added_and_deleted(sync, synced_vault):
    vault = synced_vault(sync, {OLD: claim_text()})
    watch = Watch(None, [vault.root], Index())
    watcher.poll(watch)
    assert watch.index.get("server", "boat-checklist") is None

    vault.write(SKILL, SKILL_TEXT)
    vault.push()
    watcher.poll(watch)
    row = watch.index.get("server", "boat-checklist")
    assert row is not None and row.item.record_type == "procedural" and "bilge pump" in row.item.text
    assert vault.store().get("boat-checklist")[0]["name"] == "boat-checklist"

    vault.delete(SKILL)
    vault.push()
    watcher.poll(watch)
    assert watch.index.get("server", "boat-checklist") is None


@pytest.mark.parametrize("kind", ["index", "journal"])
def test_index__shared_by_server_and_scheduler__reader_not_locked_out_by_writer(kind, tmp_path):
    # The server and the scheduler open the same index.sqlite and journal.sqlite on the data volume. A writer in the
    # middle of a commit must not lock the server's reads out ("database is locked" after the default 5 s wait).
    from pv_memory.storage.journal import Journal

    def open_db(path):
        return Index(path) if kind == "index" else Journal(path)

    path = tmp_path / f"{kind}.sqlite"
    scheduler, server = open_db(path), open_db(path)
    try:
        assert server.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert server.db.execute("PRAGMA busy_timeout").fetchone()[0] >= 30_000
        scheduler.db.execute("BEGIN EXCLUSIVE")
        server.db.execute("PRAGMA busy_timeout = 0")  # fail at once if the read would wait for the writer
        assert server.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] > 0
        scheduler.db.rollback()
    finally:
        scheduler.close()
        server.close()

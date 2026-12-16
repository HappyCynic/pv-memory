# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import time

import pytest
from conftest import CLAIM_ID, claim_text

from pv_memory.storage.backends import BACKENDS, UnknownBackend, open_store
from pv_memory.storage.backends.obsidian import SYNC_MODES
from pv_memory.storage.port import CAPABILITIES, RecordNotFound


def test_storage_port__backend_selection__default_backend(vault, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_BACKEND", raising=False)
    assert open_store(None, vault).kind == "obsidian"


def test_storage_port__backend_selection__unknown_backend_refused(vault):
    with pytest.raises(UnknownBackend) as e:
        open_store("notion", vault)
    assert "notion" in str(e.value) and "obsidian" in str(e.value)


def test_storage_port__canonical_reads__links_arrive_as_ids(vault, write_claim):
    write_claim(subject="'[[jane-doe|Jane]]'", evidence="['[[ep-01jb7q3]]']")
    (claim,) = open_store(None, vault).records("semantic")
    assert claim["subject"] == "jane-doe" and claim["evidence"] == ["ep-01jb7q3"]
    fields = {k: v for k, v in claim.items() if k != "body"}
    assert "[[" not in repr(fields)


def test_storage_port__canonical_reads__config_by_name(vault):
    assert "clients" in open_store(None, vault).read_config("scopes")


@pytest.mark.parametrize("kind", BACKENDS)
@pytest.mark.parametrize("sync", SYNC_MODES)
def test_storage_port__capability_profile__profile_complete(kind, sync, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", sync)
    secret = tmp_path / "encryption-password"
    secret.write_text("Jane Doe's test password\n")
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE", str(secret))
    profile = open_store(kind, vault).capabilities()
    assert set(profile) == set(CAPABILITIES)
    assert all(profile[name] in allowed for name, allowed in CAPABILITIES.items())


CLAIM = "10-semantic/claims/jane-doe--works_at--4V2N8K.md"


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_storage_port__single_record_reads__unknown_id(sync, synced_vault):
    vault = synced_vault(sync, {CLAIM: claim_text()})
    store = vault.store()
    store.fetch()
    record, revision = store.get(CLAIM_ID)
    assert record["statement"] == "Jane works at Acme Corp" and revision
    with pytest.raises(RecordNotFound, match="clm-UNKNOWN") as refused:
        store.get("clm-UNKNOWN")
    assert refused.value.record_id == "clm-UNKNOWN"


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_storage_port__change_feed__edit_made_in_the_app(sync, synced_vault):
    vault = synced_vault(sync, {CLAIM: claim_text()})
    store = vault.store()
    store.fetch()
    cursor = store.changes(None).cursor
    _, before = store.get(CLAIM_ID)

    vault.write(CLAIM, claim_text("Jane works at Acme Corp.\n\nShe leads the platform team.\n"))
    vault.push()
    store.fetch()
    feed = store.changes(cursor)
    (change,) = feed.changes
    assert change.record_id == CLAIM_ID and change.revision != before
    assert change.record is not None and "platform team" in change.record["body"]
    assert store.changes(feed.cursor).changes == []

    vault.delete(CLAIM)
    vault.push()
    store.fetch()
    (tombstone,) = store.changes(feed.cursor).changes
    assert tombstone.record_id == CLAIM_ID and tombstone.deleted


@pytest.mark.parametrize("sync", SYNC_MODES)
def test_storage_port__fetch__arrivals_after_a_remote_change(sync, synced_vault):
    vault = synced_vault(sync, {CLAIM: claim_text()})
    store = vault.store()
    store.fetch()
    vault.write(CLAIM, claim_text("Edited on a phone.\n"))
    commit = vault.push()
    fetched_at = time.time()
    (arrival,) = store.fetch()
    assert arrival.revision == (commit or CLAIM)
    assert arrival.made_at <= fetched_at + 1


# The write half: apply(changeset).

def _changeset(store, claim_id=CLAIM_ID, base=None, **fields):
    from pv_memory.storage.port import Changeset, Create, Edit

    _, rev = store.get(claim_id)
    creates = tuple(Create(_new_claim(i)) for i in ("A", "B"))
    return Changeset(creates, (Edit(claim_id, fields or {"superseded_by": "clm-01JB0000000A"}, base or rev),))


def _new_claim(suffix: str) -> dict:
    return {"id": f"clm-01JB000000{suffix}", "type": "semantic", "subject": "jane-doe", "predicate": "likes",
            "cardinality": "many", "value": f"thing {suffix}", "statement": f"Jane likes thing {suffix}",
            "attribution": "user-stated", "user_quote": "I like it", "trust": "first-party",
            "valid_from": "2026-11-01", "recorded_at": "2026-11-01T10:00:00+00:00", "sensitivity": "personal"}


def test_storage_port__apply_a_changeset__changeset_applied(vault, write_claim):
    write_claim()
    store = open_store(None, vault)
    _, before = store.get(CLAIM_ID)
    applied = store.apply(_changeset(store))
    assert set(applied.revisions) == {CLAIM_ID, "clm-01JB000000A", "clm-01JB000000B"} and not applied.stale
    edited, after = store.get(CLAIM_ID)
    assert edited["superseded_by"] == "clm-01JB0000000A" and after != before
    assert applied.revisions[CLAIM_ID] == after
    for suffix in ("A", "B"):
        record, rev = store.get(f"clm-01JB000000{suffix}")
        assert {k: v for k, v in record.items() if k != "body"} == _new_claim(suffix) and rev


@pytest.mark.parametrize("writes", ["conditional", "check_then_write"])
def test_storage_port__apply_a_changeset__stale_base_reported(vault, write_claim, monkeypatch, writes):
    from pv_memory.storage.backends.obsidian import PROFILES

    write_claim()
    store = open_store(None, vault)
    monkeypatch.setitem(PROFILES, "files", {**PROFILES["files"], "writes": writes})
    applied = store.apply(_changeset(store, base="0" * 20))
    assert applied.stale == (CLAIM_ID,)
    assert "superseded_by" not in store.get(CLAIM_ID)[0]
    created = {r["id"] for r in store.records("semantic")} - {CLAIM_ID}
    assert created == (set() if writes == "conditional" else {"clm-01JB000000A", "clm-01JB000000B"})


def test_storage_port__apply_a_changeset__round_trip(tmp_path):
    import shutil

    from conftest import write_skill

    from pv_memory.storage.backends.obsidian.codec import decode, encode
    from pv_memory.storage.port import record_type_of

    core = tmp_path / "mem-core"
    shutil.copytree("vault-templates/mem-core", core)
    write_skill(core)  # the templates ship no skill, so add one to cover procedural records
    count, seen = 0, set()
    for template in (core, "vault-templates/mem-episodes", "vault-templates/mem-system"):
        for entry in open_store(None, template).entries():
            if entry.record is None or record_type_of(entry.record) in (None, "system-config"):
                continue
            assert decode(encode(entry.record)) == entry.record, entry.location
            seen.add(entry.record.get("name") or entry.record.get("id"))
    for record in (_new_claim("A"), {**_new_claim("B"), "body": "Notes the user wrote.\n"}):
        assert decode(encode(record)) == ({**record, "body": ""} if "body" not in record else record)
        count += 1
    assert "trip-packing" in seen and count == 2


def test_storage_port__body_text_untouched__user_field_edit_refused(vault):
    from pv_memory.storage.port import Changeset, Edit, UserFieldEdit

    pin = vault / "00-pinned" / "pin-01JB000000GE.md"
    pin.write_text("---\nid: pin-01JB000000GE\ntype: pinned\nstatement: Never book red-eyes\n"
                   "user_quote: never red-eyes\npinned_at: 2026-01-01\napproved_by: user\napproved_rev: 0000000000000000\n"
                   "---\nMy own note.\n", encoding="utf-8")
    before = pin.read_bytes()
    store = open_store(None, vault)
    _, rev = store.get("pin-01JB000000GE")
    with pytest.raises(UserFieldEdit) as e:
        store.apply(Changeset(edits=(Edit("pin-01JB000000GE", {"statement": "Book red-eyes"}, rev),)))
    assert e.value.field == "statement" and pin.read_bytes() == before


def test_storage_port__inbox_collection__ingested_is_the_only_machine_field(vault):
    from pv_memory.storage.port import Changeset, Edit, UserFieldEdit

    note = vault / "_inbox" / "tea.md"
    note.write_text("Jane Doe prefers tea\n", encoding="utf-8")
    store = open_store(None, vault)
    (record,) = store.records("inbox_note")
    _, rev = store.get(record["id"])
    applied = store.apply(Changeset(edits=(Edit(record["id"], {"ingested": True}, rev),)))
    assert record["id"] in applied.revisions and not applied.stale
    assert not note.exists()
    (after,) = store.records("inbox_note")
    assert after["ingested"] is True and after["body"] == "Jane Doe prefers tea\n" and after["id"] == record["id"]
    note = next((vault / "_inbox" / "_settled").rglob("tea.md"))  # settled: archived, its id pinned
    assert f"id: {record['id']}" in note.read_text(encoding="utf-8")
    _, rev = store.get(record["id"])
    with pytest.raises(UserFieldEdit) as e:
        store.apply(Changeset(edits=(Edit(record["id"], {"body": "changed"}, rev),)))
    assert e.value.field == "body" and "Jane Doe prefers tea" in note.read_text(encoding="utf-8")


def test_storage_port__views_installed_through_a_changeset__off_by_default(vault, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_DASHBOARDS", raising=False)
    assert open_store(None, vault).missing_views() == []
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_DASHBOARDS", "install")
    assert len(open_store(None, vault).missing_views()) == 4

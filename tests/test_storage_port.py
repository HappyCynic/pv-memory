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

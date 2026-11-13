import pytest

from pv_memory.storage.backends import BACKENDS, UnknownBackend, open_store
from pv_memory.storage.backends.obsidian import SYNC_MODES
from pv_memory.storage.port import CAPABILITIES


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

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import logging
import os
import subprocess
from pathlib import Path

import pytest
import yaml
from conftest import CLAIM_ID, TEMPLATE, claim_text

from pv_memory.core.preflight import StoreRefused, check_store, open_checked, usable_records
from pv_memory.core.sync import Watch
from pv_memory.jobs import watcher
from pv_memory.storage.backends import UnknownBackend, open_store
from pv_memory.storage.backends.obsidian import DASHBOARDS
from pv_memory.storage.backends.obsidian.codec import claim_name_problem, decode

MEM_CORE_LAYOUT = [
    "00-pinned", "10-semantic/claims", "10-semantic/entities", "20-procedural/_proposals",
    "30-references", "40-attachments", "50-quarantine", "_inbox", "_system/activity", "_system/reports",
]


def test_obsidian__codec__wikilink_subject_decoded():
    assert decode(claim_text())["subject"] == "jane-doe"


def test_obsidian__codec__aliased_wikilink_decoded():
    assert decode(claim_text(subject="'[[jane-doe|Jane]]'"))["subject"] == "jane-doe"


def test_obsidian__codec__body_preserved():
    body = "Jane works at Acme Corp.\n\nNotes the user adds:\n- met at the --- conference\n"
    assert decode(claim_text(body))["body"] == body


def test_obsidian__config_blocks__missing_config_refused(vault):
    (vault / "_system/scopes.md").unlink()
    with pytest.raises(StoreRefused):
        open_checked(None, vault)
    (finding,) = check_store(None, vault)
    assert finding.layer == "backend" and "_system/scopes.md" in finding.location


def test_obsidian__optional_dashboards__vault_without_dashboards(vault):
    assert not (vault / "_system/dashboards").exists()
    open_checked(None, vault)
    assert check_store(None, vault) == []


def test_obsidian__optional_dashboards__four_bases_ship():
    names = sorted(p.name for p in DASHBOARDS.glob("*.base"))
    assert names == ["broken-references.base", "changed-this-week.base", "current-claims.base", "needs-review.base"]
    for path in DASHBOARDS.glob("*.base"):
        data = yaml.safe_load(path.read_text())
        assert data["filters"] and data["views"], path.name


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _commit_after_clone(tmp_path: Path, monkeypatch) -> tuple[Path, Path, str]:
    """Git mode: a server clone of a bare repo, then a new commit pushed from a device. Returns (server, device, commit)."""
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", "git")
    for var, value in {"GIT_AUTHOR_NAME": "Jane Doe", "GIT_AUTHOR_EMAIL": "jane@example.com",
                       "GIT_COMMITTER_NAME": "Jane Doe", "GIT_COMMITTER_EMAIL": "jane@example.com"}.items():
        monkeypatch.setenv(var, value)
    bare, device, server = tmp_path / "remote.git", tmp_path / "device", tmp_path / "server"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(bare))
    _git(tmp_path, "clone", "--quiet", str(bare), str(device))
    _git(device, "checkout", "--quiet", "-b", "main")
    (device / "a.md").write_text("first\n")
    _git(device, "add", ".")
    _git(device, "commit", "--quiet", "-m", "first")
    _git(device, "push", "--quiet", "origin", "main")
    _git(tmp_path, "clone", "--quiet", str(bare), str(server))

    (device / "a.md").write_text("edited on a phone\n")
    _git(device, "commit", "--quiet", "-am", "edit")
    _git(device, "push", "--quiet", "origin", "main")
    return server, device, _git(device, "rev-parse", "HEAD").strip()


def test_obsidian__sync_modes__files_mode_by_default(vault, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    profile = open_store(None, vault).capabilities()
    assert profile["writes"] == "check_then_write" and profile["history"] == "none"


def test_obsidian__sync_modes__unknown_mode_refused(vault, monkeypatch):
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", "dropbox")
    with pytest.raises(UnknownBackend):
        open_store(None, vault)
    (finding,) = check_store(None, vault)
    assert finding.layer == "backend"
    assert all(mode in finding.message for mode in ("files", "git", "encrypted"))


def test_obsidian__change_detection__git_commit_logged(tmp_path, monkeypatch, caplog):
    server, _, commit = _commit_after_clone(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"):
        lags = watcher.run_once(None, [server])
    assert [lag.revision for lag in lags] == [commit]
    assert len([r for r in caplog.records if "sync lag" in r.getMessage()]) == 1
    assert (server / "a.md").read_text() == "edited on a phone\n"
    assert watcher.run_once(None, [server]) == []


def test_obsidian__change_detection__diverged_clone_not_merged(tmp_path, monkeypatch):
    server, _, _ = _commit_after_clone(tmp_path, monkeypatch)
    (server / "b.md").write_text("made on the server\n")
    _git(server, "add", ".")
    _git(server, "commit", "--quiet", "-m", "local")
    with pytest.raises(subprocess.CalledProcessError):
        watcher.run_once(None, [server])
    assert (server / "a.md").read_text() == "first\n"


def test_obsidian__change_detection__watch_command_once(tmp_path, monkeypatch, caplog):
    from pv_memory.adapters.cli import main

    server, _, commit = _commit_after_clone(tmp_path, monkeypatch)
    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"):
        assert main(["watch", "--once", str(server)]) == 0
    (line,) = [r.getMessage() for r in caplog.records if "sync lag" in r.getMessage()]
    assert commit in line


def test_obsidian__change_detection__file_change_logged(vault, monkeypatch, caplog):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    stores = Watch(None, [vault])
    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"):
        assert watcher.poll(stores) == []
        note = vault / "_system/policies.md"
        note.write_text(note.read_text() + "\nEdited on a phone.\n")
        mtime = note.stat().st_mtime + 5
        os.utime(note, (mtime, mtime))
        (lag,) = watcher.poll(stores)
    assert lag.revision == "_system/policies.md" and lag.made_at == pytest.approx(mtime)
    messages = [r.getMessage() for r in caplog.records]
    assert any(m.startswith("sync lag") and "_system/policies.md" in m for m in messages)
    assert messages[-1].startswith("indexed 1 changes")  # the policies config, re-cached
    assert watcher.poll(stores) == []


def test_obsidian__template_conformance__fresh_template_opens_cleanly():
    assert check_store(None, TEMPLATE) == []


def test_obsidian__template_conformance__layout_present():
    missing = [d for d in MEM_CORE_LAYOUT if not (TEMPLATE / d).is_dir()]
    assert missing == []
    assert len([d for d in (TEMPLATE / "30-references").iterdir() if d.is_dir()]) >= 1
    assert (Path("vault-templates/mem-episodes")).is_dir() and (Path("vault-templates/mem-system")).is_dir()


def test_obsidian__template_conformance__plugin_data_excluded():
    assert ".obsidian/plugins/*/data.json" in (TEMPLATE / ".gitignore").read_text()


def test_obsidian__claim_naming__bad_name_caught():
    assert claim_name_problem("jane.md", CLAIM_ID) is not None
    assert "does not match" in (claim_name_problem("jane-doe--works_at--ZZZZZZ.md", CLAIM_ID) or "")
    assert claim_name_problem("jane-doe--works_at--4V2N8K.md", CLAIM_ID) is None


def test_obsidian__claim_naming__renamed_file_still_reads(vault, write_claim):
    write_claim(name="jane at acme.md")
    assert [r["id"] for r in usable_records(open_store(None, vault), "semantic")] == [CLAIM_ID]
    assert check_store(None, vault) == []


def test_obsidian__change_detection__start_announced(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    for name in ("core", "episodes"):
        (tmp_path / name).mkdir()

    def stop(_seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(watcher.time, "sleep", stop)
    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"), pytest.raises(KeyboardInterrupt):
        watcher.watch(None, [tmp_path / "core", tmp_path / "episodes"])
    lines = [r.getMessage() for r in caplog.records]
    assert [line.split()[1] for line in lines[:2]] == [str(tmp_path / "core"), str(tmp_path / "episodes")]
    assert lines[2] == "indexing into :memory:"
    assert [line for line in lines if line.startswith("first pass done")]


def test_obsidian__encoding__claim_encoded(vault):
    from pv_memory.storage.backends.obsidian.codec import decode, encode, file_path
    from pv_memory.storage.port import Changeset, Create

    record = {"id": "clm-01JB7T2K9Q4M2X", "type": "semantic", "subject": "jane-doe", "predicate": "lives_in",
              "cardinality": "one", "value": "Shelbyville", "statement": "Jane lives in Shelbyville",
              "attribution": "user-stated", "trust": "first-party", "valid_from": "2026-10-01",
              "recorded_at": "2026-11-20T15:00:00+00:00"}
    assert file_path(record) == "10-semantic/claims/jane-doe--lives_in--9Q4M2X.md"
    text = encode(record)
    assert "subject: '[[jane-doe]]'\n" in text and decode(text) == {**record, "body": ""}
    open_store(None, vault).apply(Changeset((Create(record),)))
    written = vault / "10-semantic" / "claims" / "jane-doe--lives_in--9Q4M2X.md"
    assert written.read_text(encoding="utf-8") == text
    assert claim_name_problem(written.name, record["id"]) is None


def test_obsidian__encoding__field_edit_keeps_the_body(vault, write_claim):
    from pv_memory.storage.port import Changeset, Edit

    path = write_claim(body="Jane told me this over lunch.\n\n- [ ] ask about her commute\n")
    before = path.read_text(encoding="utf-8")
    store = open_store(None, vault)
    _, rev = store.get(CLAIM_ID)
    store.apply(Changeset(edits=(Edit(CLAIM_ID, {"superseded_by": "clm-01JB0000NEWW"}, rev),)))
    after = path.read_text(encoding="utf-8")
    old_head, old_body = before.split("\n---\n", 1)
    new_head, new_body = after.split("\n---\n", 1)
    assert new_body == old_body and new_head == old_head + "\nsuperseded_by: clm-01JB0000NEWW"


def test_obsidian__claim_naming__encrypted_mode_names_by_id():
    from pv_memory.storage.backends.obsidian.codec import file_path

    record = {"id": "clm-01JB7T2K9Q4M2X", "type": "semantic", "subject": "jane-doe", "predicate": "lives_in"}
    path = file_path(record, encrypted=True)
    assert path == "10-semantic/claims/clm-01JB7T2K9Q4M2X.md" and "jane" not in path and "lives_in" not in path
    assert claim_name_problem("clm-01JB7T2K9Q4M2X.md", record["id"], encrypted=True) is None
    assert claim_name_problem("clm-01JB7T2K9Q4M2X.md", record["id"]) is not None


# Dashboard install (add-client-integrations)

def _dashboards_dep(tmp_path, vault, monkeypatch, setting):
    from test_configuration import Deployment

    if setting is None:
        monkeypatch.delenv("PV_MEMORY_OBSIDIAN_DASHBOARDS", raising=False)
    else:
        monkeypatch.setenv("PV_MEMORY_OBSIDIAN_DASHBOARDS", setting)
    return Deployment(tmp_path, vault, monkeypatch)


def test_obsidian__dashboard_install__missing_dashboards_installed_when_opted_in(tmp_path, vault, monkeypatch):
    folder = vault / "_system" / "dashboards"
    folder.mkdir(parents=True)
    (folder / "needs-review.base").write_text("filters: 'review == \"pending\"'\n# Jane's own edit\n", encoding="utf-8")
    dep = _dashboards_dep(tmp_path, vault, monkeypatch, "install")
    done = dep.flush()
    assert done.views == ["broken-references.base", "changed-this-week.base", "current-claims.base"]
    assert sorted(p.name for p in folder.iterdir()) == sorted([*done.views, "needs-review.base"])
    assert "# Jane's own edit" in (folder / "needs-review.base").read_text(encoding="utf-8")
    shipped = Path("src/pv_memory/storage/backends/obsidian/dashboards/current-claims.base").read_text()
    assert (folder / "current-claims.base").read_text(encoding="utf-8") == shipped
    message = subprocess.run(["git", "-C", str(dep.system.root), "log", "-1", "--format=%B"], capture_output=True,
                             text=True, check=True).stdout
    assert "Refs: dashboards" in message and "Client: pv-memory" in message
    ledger = "".join(p.read_text() for p in (dep.system.root / "ledger").glob("*.jsonl"))
    assert '"views": ["broken-references.base"' in ledger
    assert dep.flush().views == []  # nothing left to install


def test_obsidian__dashboard_install__nothing_installed_by_default(tmp_path, vault, monkeypatch):
    dep = _dashboards_dep(tmp_path, vault, monkeypatch, None)
    assert dep.flush().views == []
    assert not (vault / "_system" / "dashboards").exists()
    ledger = dep.system.root / "ledger"
    assert not ledger.exists() or "dashboards" not in "".join(p.read_text() for p in ledger.glob("*.jsonl"))

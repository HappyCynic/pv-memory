import logging
import subprocess
from pathlib import Path

import pytest
import yaml
from conftest import CLAIM_ID, TEMPLATE, claim_text

from pv_memory.core.preflight import StoreRefused, check_store, open_checked, usable_records
from pv_memory.jobs import watcher
from pv_memory.storage.backends import open_store
from pv_memory.storage.backends.obsidian_git import DASHBOARDS
from pv_memory.storage.backends.obsidian_git.codec import claim_name_problem, decode

MEM_CORE_LAYOUT = [
    "00-pinned", "10-semantic/claims", "10-semantic/entities", "20-procedural/_proposals",
    "30-references", "40-attachments", "50-quarantine", "_inbox", "_system/activity", "_system/reports",
]


def test_obsidian_git__codec__wikilink_subject_decoded():
    assert decode(claim_text())["subject"] == "jane-doe"


def test_obsidian_git__codec__aliased_wikilink_decoded():
    assert decode(claim_text(subject="'[[jane-doe|Jane]]'"))["subject"] == "jane-doe"


def test_obsidian_git__codec__body_preserved():
    body = "Jane works at Acme Corp.\n\nNotes the user adds:\n- met at the --- conference\n"
    assert decode(claim_text(body))["body"] == body


def test_obsidian_git__config_blocks__missing_config_refused(vault):
    (vault / "_system/scopes.md").unlink()
    with pytest.raises(StoreRefused):
        open_checked(None, vault)
    (finding,) = check_store(None, vault)
    assert finding.layer == "backend" and "_system/scopes.md" in finding.location


def test_obsidian_git__optional_dashboards__vault_without_dashboards(vault):
    assert not (vault / "_system/dashboards").exists()
    open_checked(None, vault)
    assert check_store(None, vault) == []


def test_obsidian_git__optional_dashboards__four_bases_ship():
    names = sorted(p.name for p in DASHBOARDS.glob("*.base"))
    assert names == ["broken-references.base", "changed-this-week.base", "current-claims.base", "needs-review.base"]
    for path in DASHBOARDS.glob("*.base"):
        data = yaml.safe_load(path.read_text())
        assert data["filters"] and data["views"], path.name


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def test_obsidian_git__server_clone_sync__lag_logged(tmp_path, monkeypatch, caplog):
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
    commit = _git(device, "rev-parse", "HEAD").strip()

    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"):
        lags = watcher.run_once(None, [server])
    assert [lag.revision for lag in lags] == [commit]
    assert [r for r in caplog.records if "sync lag" in r.getMessage()] and len(caplog.records) == 1
    assert watcher.run_once(None, [server]) == []


def test_obsidian_git__template_conformance__fresh_template_opens_cleanly():
    assert check_store(None, TEMPLATE) == []


def test_obsidian_git__template_conformance__layout_present():
    missing = [d for d in MEM_CORE_LAYOUT if not (TEMPLATE / d).is_dir()]
    assert missing == []
    assert len([d for d in (TEMPLATE / "30-references").iterdir() if d.is_dir()]) >= 1
    assert (Path("vault-templates/mem-episodes")).is_dir() and (Path("vault-templates/mem-system")).is_dir()


def test_obsidian_git__template_conformance__plugin_data_excluded():
    assert ".obsidian/plugins/*/data.json" in (TEMPLATE / ".gitignore").read_text()


def test_obsidian_git__claim_naming__bad_name_caught():
    assert claim_name_problem("jane.md", CLAIM_ID) is not None
    assert "does not match" in (claim_name_problem("jane-doe--works_at--ZZZZZZ.md", CLAIM_ID) or "")
    assert claim_name_problem("jane-doe--works_at--4V2N8K.md", CLAIM_ID) is None


def test_obsidian_git__claim_naming__renamed_file_still_reads(vault, write_claim):
    write_claim(name="jane at acme.md")
    assert [r["id"] for r in usable_records(open_store(None, vault), "semantic")] == [CLAIM_ID]
    assert check_store(None, vault) == []

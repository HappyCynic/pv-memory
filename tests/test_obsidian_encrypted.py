# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Encrypted mode, compatible with the Fit plugin. Vectors come from Fit's method run in Node's WebCrypto."""
import base64
import logging
import subprocess
from pathlib import Path

import pytest

from pv_memory.core.preflight import check_store
from pv_memory.jobs import watcher
from pv_memory.storage.backends import UnknownBackend, open_store
from pv_memory.storage.backends.obsidian import fit

PASSWORD = "correct horse battery staple"
PATH = "10-semantic/claims/jane-doe--works_at--4V2N8K.md"
FIT_PATH = (
    "38MihxQ9QmJQuTW9HVDsl-m4EK1VUkTZaE44/jZ9unRwjqC8GP4EGe_wcTJdOW6oHVg/"
    "hJJhkVw0TGkJ_SEXTZSwZHufpiM1DqSmvOuXGFnrwfc-z7sPVfB6OewypE8j"
)
TEXT = "---\nid: clm-01JB7Q4V2N8K\nsubject: '[[jane-doe]]'\n---\nJane works at Acme Corp. Caf\u00e9 \u2615\n"
FIT_BLOB = base64.b64decode(
    "AQIDBAUGBwgJCgsMoy3/8WGpDOcLFdInG2i5NcxtTY9JrFWTq5QdTt8z6QDXsnpzSxK4pYw9MTLjqOPMbYcOso8COB/5OK6+rzGK82ks5umz"
    "1CvxAayrxTTC8izqhZuZ4C+Jt9ibKX7ZEwoqygL1N+lUCR9kJCj6FVCKpe5iSVrEYlSnM11QkQ5PGRXMGFzXVo+fIg=="
)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _put(device: Path, path: str, text: str) -> None:
    target = device / fit.encrypt_path(PASSWORD, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(fit.encrypt_content(PASSWORD, text.encode("utf-8")))


def _encrypted_remote(tmp_path: Path, monkeypatch, password: str = PASSWORD, notes: dict[str, str] | None = None):
    """A bare remote holding Fit-encrypted notes, a device clone, and a vault folder with its bare clone."""
    for var, value in {"GIT_AUTHOR_NAME": "Jane Doe", "GIT_AUTHOR_EMAIL": "jane@example.com",
                       "GIT_COMMITTER_NAME": "Jane Doe", "GIT_COMMITTER_EMAIL": "jane@example.com"}.items():
        monkeypatch.setenv(var, value)
    secret = tmp_path / "encryption-password"
    secret.write_text(password + "\n")
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", "encrypted")
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE", str(secret))
    bare, device, vault = tmp_path / "remote.git", tmp_path / "device", tmp_path / "vault"
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(bare))
    _git(tmp_path, "clone", "--quiet", str(bare), str(device))
    _git(device, "checkout", "--quiet", "-b", "main")
    for path, text in (notes or {PATH: TEXT, "00-pinned/identity.md": "Jane Doe\n"}).items():
        _put(device, path, text)
    _git(device, "add", ".")
    _git(device, "commit", "--quiet", "-m", "first")
    _git(device, "push", "--quiet", "origin", "main")
    vault.mkdir()
    _git(tmp_path, "clone", "--quiet", "--bare", str(bare), str(vault / ".pv-memory" / "remote.git"))
    return device, vault


def test_obsidian__encrypted_mode__fit_vectors_decrypt():
    assert fit.decrypt_path(PASSWORD, FIT_PATH) == PATH
    assert fit.decrypt_content(PASSWORD, FIT_BLOB).decode("utf-8") == TEXT
    assert fit.encrypt_path(PASSWORD, PATH) == FIT_PATH
    data = "binary \x00\xff".encode("latin-1")
    assert fit.decrypt_content(PASSWORD, fit.encrypt_content(PASSWORD, data)) == data


def test_obsidian__encrypted_mode__encrypted_remote_read(tmp_path, monkeypatch, caplog):
    device, vault = _encrypted_remote(tmp_path, monkeypatch)
    assert watcher.run_once(None, [vault]) == []
    assert (vault / PATH).read_text(encoding="utf-8") == TEXT
    assert (vault / "00-pinned/identity.md").read_text() == "Jane Doe\n"

    _put(device, PATH, TEXT.replace("Acme Corp", "Globex"))
    (device / fit.encrypt_path(PASSWORD, "00-pinned/identity.md")).unlink()
    _git(device, "add", "-A")
    _git(device, "commit", "--quiet", "-m", "edit on a phone")
    _git(device, "push", "--quiet", "origin", "main")
    commit = _git(device, "rev-parse", "HEAD").strip()

    with caplog.at_level(logging.INFO, logger="pv_memory.watcher"):
        lags = watcher.run_once(None, [vault])
    assert [lag.revision for lag in lags] == [commit]
    assert "Globex" in (vault / PATH).read_text(encoding="utf-8")
    assert not (vault / "00-pinned/identity.md").exists()


def test_obsidian__encrypted_mode__wrong_password_refused(tmp_path, monkeypatch):
    _, vault = _encrypted_remote(tmp_path, monkeypatch)
    (tmp_path / "encryption-password").write_text("not the password\n")
    with pytest.raises(ValueError, match="decrypts none"):
        watcher.run_once(None, [vault])
    assert sorted(p.name for p in vault.iterdir()) == [".pv-memory"]
    assert not (vault / ".pv-memory/manifest.json").exists()


def test_obsidian__encrypted_mode__unsafe_path_skipped(tmp_path, monkeypatch):
    _, vault = _encrypted_remote(tmp_path, monkeypatch, notes={PATH: TEXT, "../escape.md": "outside\n"})
    watcher.run_once(None, [vault])
    assert not (tmp_path / "escape.md").exists()
    assert (vault / PATH).read_text(encoding="utf-8") == TEXT


def test_obsidian__encrypted_mode__password_required(tmp_path, monkeypatch):
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", "encrypted")
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE", raising=False)
    with pytest.raises(UnknownBackend, match="needs a password"):
        open_store(None, tmp_path)
    empty = tmp_path / "encryption-password"
    empty.write_text("\n")
    monkeypatch.setenv("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE", str(empty))
    (finding,) = check_store(None, tmp_path)
    assert finding.layer == "backend" and "PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE" in finding.message

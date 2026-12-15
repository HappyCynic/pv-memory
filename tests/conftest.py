# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Shared fixtures: a disposable copy of the mem-core template and synthetic claims."""
import shutil
from pathlib import Path

import pytest

TEMPLATE = Path("vault-templates/mem-core")
CLAIM_ID = "clm-01JB7Q4V2N8K"
CLAIM_FIELDS = {
    "id": CLAIM_ID,
    "type": "semantic",
    "subject": "'[[jane-doe]]'",
    "predicate": "works_at",
    "cardinality": "one",
    "value": "Acme Corp",
    "statement": "Jane works at Acme Corp",
    "attribution": "user-stated",
    "user_quote": "Jane just started at Acme last week",
    "trust": "first-party",
    "valid_from": "2026-10-14",
    "recorded_at": "2026-10-21T14:05:00-05:00",
    "sensitivity": "personal",
}


def claim_text(body: str = "Jane works at Acme Corp.\n", **fields: str | None) -> str:
    merged = {**CLAIM_FIELDS, **fields}
    lines = [f"{k}: {v}" for k, v in merged.items() if v is not None]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


@pytest.fixture(autouse=True)
def _git_config_isolated(monkeypatch, tmp_path_factory):
    """Tests never read the developer's git config, so a signing setup (commit.gpgsign with a key agent that
    prompts) cannot stall the commits the sync-mode tests make."""
    empty = tmp_path_factory.getbasetemp() / "gitconfig"
    empty.touch()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture(autouse=True)
def _no_canonicalizer_model(monkeypatch):
    """Tests use core's exact matcher unless they choose a canonicalizer, so no model downloads during a test run
    even where the fastembed extra is installed."""
    monkeypatch.setenv("PV_MEMORY_CANONICALIZER", "none")
    monkeypatch.delenv("PV_MEMORY_CANONICALIZER_THRESHOLD", raising=False)


@pytest.fixture(autouse=True)
def _index_in_memory(monkeypatch):
    """Tests never write an index or journal to a deployment's data directory."""
    monkeypatch.delenv("PV_MEMORY_INDEX", raising=False)
    monkeypatch.delenv("PV_MEMORY_DATA_DIR", raising=False)


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "mem-core"
    shutil.copytree(TEMPLATE, root)
    return root


@pytest.fixture
def write_claim(vault: Path):
    def write(name: str = "jane-doe--works_at--4V2N8K.md", body: str = "Jane works at Acme Corp.\n", **fields: str | None) -> Path:
        path = vault / "10-semantic" / "claims" / name
        path.write_text(claim_text(body, **fields), encoding="utf-8")
        return path

    return write


class SyncedVault:
    """A server vault in one sync mode, and a device that edits it the way that mode's devices do.

    Files mode edits the folder directly, as an outside sync service would. Git and encrypted modes edit
    a device clone and push; the server sees the edit after `store.fetch()`.
    """

    def __init__(self, tmp_path: Path, mode: str, monkeypatch, notes: dict[str, str]):
        import os
        import subprocess

        from pv_memory.storage.backends.obsidian import fit

        self.mode, self._fit, self._os = mode, fit, os
        self.password = "correct horse battery staple"
        monkeypatch.setenv("PV_MEMORY_OBSIDIAN_SYNC", mode)
        for var, value in {"GIT_AUTHOR_NAME": "Jane Doe", "GIT_AUTHOR_EMAIL": "jane@example.com",
                           "GIT_COMMITTER_NAME": "Jane Doe", "GIT_COMMITTER_EMAIL": "jane@example.com"}.items():
            monkeypatch.setenv(var, value)
        self.root = tmp_path / "server"

        def git(cwd: Path, *args: str) -> str:
            return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

        self._git = git
        if mode == "files":
            self.device = self.root
            self.root.mkdir()
            for path, text in notes.items():
                self.write(path, text)
            return
        secret = tmp_path / "encryption-password"
        secret.write_text(self.password + "\n")
        monkeypatch.setenv("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE", str(secret))
        bare, self.device = tmp_path / "remote.git", tmp_path / "device"
        git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(bare))
        git(tmp_path, "clone", "--quiet", str(bare), str(self.device))
        git(self.device, "checkout", "--quiet", "-b", "main")
        for path, text in notes.items():
            self.write(path, text)
        self.push("seed")
        if mode == "git":
            git(tmp_path, "clone", "--quiet", str(bare), str(self.root))
        else:
            self.root.mkdir()
            git(tmp_path, "clone", "--quiet", "--bare", str(bare), str(self.root / ".pv-memory" / "remote.git"))

    def _target(self, path: str) -> Path:
        return self.device / (self._fit.encrypt_path(self.password, path) if self.mode == "encrypted" else path)

    def write(self, path: str, text: str) -> None:
        target = self._target(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if self.mode == "encrypted":
            target.write_bytes(self._fit.encrypt_content(self.password, text.encode("utf-8")))
        else:
            target.write_text(text, encoding="utf-8")
        if self.mode == "files":  # a sync service's write moves the time, even within the clock's resolution
            stat = target.stat()
            self._os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    def delete(self, path: str) -> None:
        self._target(path).unlink()

    def push(self, message: str = "edit on a device") -> str | None:
        if self.mode == "files":
            return None
        self._git(self.device, "add", "-A")
        self._git(self.device, "commit", "--quiet", "-m", message)
        self._git(self.device, "push", "--quiet", "origin", "main")
        return self._git(self.device, "rev-parse", "HEAD").strip()

    def store(self):
        from pv_memory.storage.backends import open_store

        return open_store(None, self.root)


@pytest.fixture
def synced_vault(tmp_path: Path, monkeypatch):
    def make(mode: str, notes: dict[str, str] | None = None) -> SyncedVault:
        return SyncedVault(tmp_path, mode, monkeypatch, notes or {})

    return make


def note_text(fields: dict, body: str = "") -> str:
    """Any record as an Obsidian note with flat frontmatter."""
    return "---\n" + "\n".join(f"{k}: {v}" for k, v in fields.items() if v is not None) + "\n---\n" + body


def write_skill(root: Path, name: str = "trip-packing", status: str = "proposed", **metadata: str) -> Path:
    """A synthetic procedural record (Agent Skills format) in a vault copy; the templates ship none."""
    path = root / "20-procedural" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    extra = "".join(f"\n  {k}: {v}" for k, v in metadata.items())
    path.write_text(
        f"---\nname: {name}\ndescription: How to pack for Jane Doe's trips. Use when a trip is booked.\n"
        f"metadata:\n  pv_type: procedural\n  version: 0.1.0\n  status: {status}{extra}\n---\n"
        "# Trip packing\n\n1. Check the trip's dates and destination before suggesting a list.\n",
        encoding="utf-8")
    return path


def memory_for(root: Path, episodes: Path | None = None):
    """Core's view of a files-mode vault: indexed in memory, with a fresh journal."""
    from pv_memory.core import indexing
    from pv_memory.core.recall import Memory
    from pv_memory.storage.backends import open_store
    from pv_memory.storage.index import Index
    from pv_memory.storage.journal import Journal

    index = Index()
    indexing.rebuild(index, root.name, open_store(None, root))
    return Memory(index, Journal(), store=root.name, episodes=open_store(None, episodes) if episodes else None)


TEMPLATE_CLIENTS = ("claude", "claude-code", "chatgpt", "gemini", "muse")


@pytest.fixture
def bearer(monkeypatch):
    """Bind bearer tokens for in-process tool calls, as the HTTP path would (ADR-020).

    `bearer(token, clients)` configures a token allowing `clients`; `bearer.use(token)` makes later calls present it
    (None: no token). The first token bound is the one presented until `use` changes it."""
    import hashlib

    from pv_memory.adapters import mcp_server
    from pv_memory.core import access

    class Bearer:
        def __init__(self):
            self.entries, self.current = [], None

        def __call__(self, token: str = "test-token", clients=TEMPLATE_CLIENTS) -> str:
            self.entries.append({"label": f"t{len(self.entries)}", "clients": list(clients),
                                 "sha256": hashlib.sha256(token.encode()).hexdigest()})
            monkeypatch.setattr(mcp_server, "_tokens", access.parse({"tokens": self.entries}))
            if self.current is None:
                self.use(token)
            return token

        def use(self, token: str | None) -> None:
            self.current = token
            monkeypatch.setattr(mcp_server, "_headers",
                                lambda ctx: {"Authorization": f"Bearer {token}"} if token else None)

    return Bearer()

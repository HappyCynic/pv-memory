"""File and Git access for the obsidian backend. Nothing outside this package imports it."""
from __future__ import annotations

import json
import logging
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidTag

from pv_memory.storage.backends.obsidian import fit

SKIP_PARTS = {".obsidian", ".trash", ".git", ".pv-memory"}
STATE_DIR = ".pv-memory"
log = logging.getLogger("pv_memory.storage.obsidian")


class UnknownCommit(LookupError):
    """A cursor names a commit the clone does not have, for example after history was rewritten."""


def tracked(path: str) -> bool:
    """Whether a vault-relative path holds a note the backend reads."""
    return path.endswith(".md") and not SKIP_PARTS & set(PurePosixPath(path).parts)


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root)

    def markdown_files(self) -> Iterator[Path]:
        yield from sorted(p for p in self.root.rglob("*.md") if tracked(p.relative_to(self.root).as_posix()))

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class FileWatch:
    """Files mode: notice files an outside sync service changed, by modification time.

    The first scan is a baseline. Each later scan returns (path, mtime) for files that are new or
    whose mtime moved since the previous scan. Deletions carry no time, so they are not returned.
    """

    def __init__(self, vault: Vault):
        self.vault = vault
        self.seen: dict[str, int] | None = None

    def scan(self) -> list[tuple[str, float]]:
        now = {
            p.relative_to(self.vault.root).as_posix(): p.stat().st_mtime_ns for p in self.vault.markdown_files()
        }
        before, self.seen = self.seen, now
        if before is None:
            return []
        changed = [(path, ns) for path, ns in now.items() if before.get(path) != ns]
        return [(path, ns / 1e9) for path, ns in sorted(changed, key=lambda item: item[1])]


class GitClone:
    """Git mode: keep the server's clone current with its remote."""

    def __init__(self, path: Path, ref: str = "origin/main"):
        self.path = Path(path)
        self.ref = ref

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "-C", str(self.path), *args], check=check, capture_output=True, text=True)

    def head(self) -> str | None:
        out = self._git("rev-parse", "--verify", "--quiet", self.ref, check=False)
        return out.stdout.strip() or None

    def pull(self) -> list[tuple[str, int]]:
        """Fetch, fast-forward the working tree, and return (commit, commit time) for each new commit, oldest first.

        A clone that cannot fast-forward (local edits or a diverged branch) raises, rather than merging.
        """
        before = self.head()
        self._git("fetch", "--quiet")
        after = self.head()
        if after is None or after == before:
            return []
        self._git("merge", "--ff-only", "--quiet", self.ref)
        span = f"{before}..{after}" if before else after
        out = self._git("log", "--reverse", "--format=%H %ct", span)
        return [(sha, int(ts)) for sha, ts in (line.split() for line in out.stdout.splitlines())]

    def checked_out(self) -> str | None:
        """The commit the working tree holds."""
        return self._git("rev-parse", "--verify", "--quiet", "HEAD", check=False).stdout.strip() or None

    def diff(self, since: str) -> list[tuple[str, str, bytes | None]]:
        """(status, path, the file's bytes at `since` for a deletion) for each note changed since that commit."""
        head = self.checked_out()
        if self._git("cat-file", "-e", f"{since}^{{commit}}", check=False).returncode:
            raise UnknownCommit(since)
        if head is None or head == since:
            return []
        changed = _name_status(self._git("diff", "--name-status", "--no-renames", "-z", since, head).stdout)
        return [(status, path, self._git_bytes("show", f"{since}:{path}") if status == "D" else None)
                for status, path in changed if tracked(path)]

    def _git_bytes(self, *args: str) -> bytes:
        return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True).stdout


class EncryptedClone:
    """Encrypted mode: a bare clone of a Fit-encrypted remote, decrypted into the vault folder.

    The bare clone and a manifest of what was decrypted live in `.pv-memory/` inside the vault folder.
    Only files named in the manifest are ever rewritten or removed.
    """

    def __init__(self, root: Path, password: str, ref: str = "refs/remotes/origin/main"):
        self.root = Path(root)
        self.password = password
        self.ref = ref
        self.git_dir = self.root / STATE_DIR / "remote.git"
        self.manifest_path = self.root / STATE_DIR / "manifest.json"

    def _git(self, *args: str, check: bool = True, text: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "--git-dir", str(self.git_dir), *args], check=check, capture_output=True, text=text)

    def head(self) -> str | None:
        return self._git("rev-parse", "--verify", "--quiet", self.ref, check=False).stdout.strip() or None

    def pull(self) -> list[tuple[str, int]]:
        """Fetch, decrypt the remote's tree into the vault folder, and return (commit, time) for new commits.

        The first pull only decrypts; it reports no commits. A password that decrypts no path raises
        before anything is written.
        """
        if not self.git_dir.is_dir():
            raise FileNotFoundError(f"no encrypted clone at {self.git_dir}; clone the remote there with `git clone --bare`")
        before = self.head()
        self._git("fetch", "--quiet", "origin", f"+refs/heads/main:{self.ref}")
        after = self.head()
        if after is None:
            return []
        manifest = self._manifest()
        if manifest.get("commit") != after:
            self._decrypt_tree(after, manifest)
        if before is None or before == after:
            return []
        out = self._git("log", "--reverse", "--format=%H %ct", f"{before}..{after}")
        return [(sha, int(ts)) for sha, ts in (line.split() for line in out.stdout.splitlines())]

    def current(self) -> str | None:
        """The commit last decrypted into the vault folder."""
        commit = self._manifest().get("commit")
        return commit if isinstance(commit, str) else None

    def diff(self, since: str) -> list[tuple[str, str, bytes | None]]:
        """As GitClone.diff, between `since` and the commit last decrypted, with decrypted paths and bytes."""
        head = self.current()
        if self._git("cat-file", "-e", f"{since}^{{commit}}", check=False).returncode:
            raise UnknownCommit(since)
        if head is None or head == since:
            return []
        out = []
        for status, encrypted_path in _name_status(self._git("diff", "--name-status", "--no-renames", "-z", since, head).stdout):
            try:
                path = fit.decrypt_path(self.password, encrypted_path)
                old = (fit.decrypt_content(self.password, self._git("cat-file", "blob", f"{since}:{encrypted_path}", text=False).stdout)
                       if status == "D" else None)
            except (InvalidTag, ValueError, UnicodeDecodeError):
                continue
            if tracked(path) and _safe_relative(path):
                out.append((status, path, old))
        return out

    def _manifest(self) -> dict:
        try:
            return json.loads(self.manifest_path.read_text())
        except FileNotFoundError:
            return {"commit": None, "files": {}}

    def _decrypt_tree(self, commit: str, manifest: dict) -> None:
        listing = self._git("ls-tree", "-r", "-z", commit).stdout
        blobs: dict[str, str] = {}
        failed = 0
        for item in filter(None, listing.split("\0")):
            meta, encrypted_path = item.split("\t", 1)
            mode, kind, sha = meta.split()
            if kind != "blob" or mode == "120000":
                continue
            try:
                path = fit.decrypt_path(self.password, encrypted_path)
            except (InvalidTag, ValueError, UnicodeDecodeError):
                failed += 1
                continue
            if _safe_relative(path):
                blobs[path] = sha
            else:
                log.warning("skipped a decrypted path that would leave the vault folder")
        if failed and not blobs:
            raise ValueError("the encryption password decrypts none of the remote's paths; check the password secret")
        if failed:
            log.warning("skipped %d remote paths that do not decrypt with the encryption password", failed)

        previous: dict[str, str] = manifest.get("files", {})
        written: dict[str, str] = {}
        for path, sha in blobs.items():
            target = self.root / path
            if previous.get(path) == sha and target.is_file():
                written[path] = sha
                continue
            blob = self._git("cat-file", "blob", sha, text=False).stdout
            try:
                data = fit.decrypt_content(self.password, blob)
            except (InvalidTag, ValueError):
                log.warning("skipped a remote file whose content does not decrypt with the encryption password")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".pv-memory-tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            written[path] = sha
        for path in set(previous) - set(blobs):
            (self.root / path).unlink(missing_ok=True)
        self.manifest_path.write_text(json.dumps({"commit": commit, "files": written}, indent=1, sort_keys=True))


def _name_status(out: str) -> list[tuple[str, str]]:
    """Parse `git diff --name-status -z` output into (status letter, path) pairs."""
    fields = out.split("\0")
    return [(fields[i][0], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def _safe_relative(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return bool(parts) and not path.startswith("/") and ".." not in parts and parts[0] not in {STATE_DIR, ".git"}

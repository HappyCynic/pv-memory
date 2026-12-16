# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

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


# Who pv-memory commits as when the deployment sets no Git identity; On-Behalf-Of names the person.
IDENTITY = ("-c", "user.name=pv-memory", "-c", "user.email=pv-memory@localhost")
PUSH_TRIES = 3


class PushFailed(RuntimeError):
    """The remote refused a push three times for a reason other than having moved."""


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

    def commit_and_push(self, paths: list[str], message: str) -> tuple[str | None, list[str]]:
        """Commit the written paths as one commit and push it. When the remote moved, fetch: if it changed any of
        these paths, drop the commit, reset to the remote and return those paths as stale; otherwise rebase and
        push again, up to three times. Returns (the pushed commit, stale paths)."""
        self._git("add", "--", *paths)
        self._git(*IDENTITY, "commit", "--quiet", "-m", message)
        for _ in range(PUSH_TRIES):
            if self._git("push", "--quiet", "origin", "HEAD:main", check=False).returncode == 0:
                self._git("fetch", "--quiet")
                return self.checked_out(), []
            base = self._git("rev-parse", "HEAD~1").stdout.strip()
            self._git("fetch", "--quiet")
            moved = set(filter(None, self._git("diff", "--name-only", "-z", base, self.ref).stdout.split("\0")))
            if stale := sorted(moved & set(paths)):
                self._git("reset", "--quiet", "--hard", self.ref)
                return None, stale
            if self._git(*IDENTITY, "rebase", "--quiet", self.ref, check=False).returncode:
                self._git("rebase", "--abort", check=False)
                self._git("reset", "--quiet", "--hard", self.ref)
                return None, list(paths)
        self._git("reset", "--quiet", "--hard", self.ref)  # leave the clone able to fast-forward next time
        raise PushFailed(f"the remote refused the push {PUSH_TRIES} times")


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

    def commit_and_push(self, files: dict[str, bytes], message: str,
                        removed: list[str] | tuple[str, ...] = ()) -> tuple[str | None, list[str]]:
        """Encrypt each written file and its path as Fit does, commit them onto the remote's tree in the bare clone,
        and push. When the remote moved, fetch: if it changed any of these paths, return them as stale without
        pushing; otherwise build the commit again on the new remote head, up to three times."""
        index = self.root / STATE_DIR / "flush.index"
        env = {**os.environ, "GIT_INDEX_FILE": str(index)}

        def git(*args: str, data: bytes | None = None) -> str:
            out = subprocess.run(["git", "--git-dir", str(self.git_dir), *IDENTITY, *args], input=data, env=env,
                                 check=True, capture_output=True)
            return out.stdout.decode().strip()

        sealed = {fit.encrypt_path(self.password, path): fit.encrypt_content(self.password, data)
                  for path, data in files.items()}
        blobs = {enc: git("hash-object", "-w", "--stdin", data=blob) for enc, blob in sealed.items()}
        by_encrypted = {fit.encrypt_path(self.password, path): path for path in files}
        gone = {fit.encrypt_path(self.password, path): path for path in removed}
        for _ in range(PUSH_TRIES):
            parent = self.head()
            if parent:
                git("read-tree", parent)
            else:
                index.unlink(missing_ok=True)
            for enc, sha in blobs.items():
                git("update-index", "--add", "--cacheinfo", f"100644,{sha},{enc}")
            if gone:  # mode 0 removes the entry; a bare clone has no work tree for --force-remove
                git("update-index", "--index-info",
                    data="".join(f"0 {'0' * 40}\t{enc}\n" for enc in gone).encode("utf-8"))
            tree = git("write-tree")
            commit = git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", message)
            pushed = self._git("push", "--quiet", "origin", f"{commit}:refs/heads/main", check=False).returncode == 0
            if pushed:
                self._git("update-ref", self.ref, commit)
                manifest = self._manifest()
                manifest.setdefault("files", {}).update({path: blobs[enc] for enc, path in by_encrypted.items()})
                for path in gone.values():
                    manifest["files"].pop(path, None)
                manifest["commit"] = commit
                self.manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
                index.unlink(missing_ok=True)
                return commit, []
            self._git("fetch", "--quiet", "origin", f"+refs/heads/main:{self.ref}")
            moved = set(filter(None, self._git("diff", "--name-only", "-z", parent or "", self.ref).stdout.split("\0"))) \
                if parent else set()
            if stale := sorted({**by_encrypted, **gone}[enc] for enc in moved & (set(blobs) | set(gone))):
                index.unlink(missing_ok=True)
                return None, stale
        raise PushFailed(f"the remote refused the push {PUSH_TRIES} times")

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

"""File and Git access for the obsidian-git backend. Nothing outside this package imports it."""
from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

SKIP_PARTS = {".obsidian", ".trash", ".git"}


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root)

    def markdown_files(self) -> Iterator[Path]:
        yield from sorted(p for p in self.root.rglob("*.md") if not SKIP_PARTS & set(p.relative_to(self.root).parts))

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class GitClone:
    def __init__(self, path: Path, ref: str = "origin/main"):
        self.path = Path(path)
        self.ref = ref

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "-C", str(self.path), *args], check=check, capture_output=True, text=True)

    def head(self) -> str | None:
        out = self._git("rev-parse", "--verify", "--quiet", self.ref, check=False)
        return out.stdout.strip() or None

    def fetch(self) -> list[tuple[str, int]]:
        """Fetch, and return (commit, commit time) for each commit new on the remote ref, oldest first."""
        before = self.head()
        self._git("fetch", "--quiet")
        after = self.head()
        if after is None or after == before:
            return []
        span = f"{before}..{after}" if before else after
        out = self._git("log", "--reverse", "--format=%H %ct", span)
        return [(sha, int(ts)) for sha, ts in (line.split() for line in out.stdout.splitlines())]

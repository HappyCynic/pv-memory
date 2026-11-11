"""Read-only vault access for core. Phase 0 implements listing, reading and the git clone helper."""
from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root)

    def markdown_files(self) -> Iterator[Path]:
        yield from sorted(p for p in self.root.rglob("*.md") if ".obsidian" not in p.parts)

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class GitClone:
    def __init__(self, path: Path):
        self.path = Path(path)

    def fetch(self) -> None:
        subprocess.run(["git", "-C", str(self.path), "fetch", "--quiet"], check=True)

    def last_remote_commit_time(self, ref: str = "origin/main") -> int:
        out = subprocess.run(["git", "-C", str(self.path), "log", "-1", "--format=%ct", ref], check=True, capture_output=True, text=True)
        return int(out.stdout.strip())

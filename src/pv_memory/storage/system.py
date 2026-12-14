# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Storage: the system store (mem-system), a local Git repo in every sync mode, whatever the core backend.

It holds server-side state that must survive a rebuild but is not memory content: the changeset ledger
(`ledger/<yyyy-mm>.jsonl`), the access journal (`journal/<yyyy-mm-dd>.jsonl`), tombstones, eval probes and results,
and reports. It sits outside the storage port because it is always Git and never a notes app. No device or sync
service touches it; its only writer is the flusher, which appends JSONL and commits with the changeset's trailers.
A remote is optional, for backup: with PV_MEMORY_SYSTEM_REPO set, each commit is pushed there.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml

PROBES = Path("evals") / "probes.yaml"
DEFAULT_LOCATION = "/data/stores/mem-system"
IDENTITY = ("-c", "user.name=pv-memory", "-c", "user.email=pv-memory@localhost")
README = ("# mem-system\n\nServer-side state written by pv-memory's flusher: the changeset ledger (`ledger/`), the "
          "access journal (`journal/`), tombstones (`tombstones/`), eval probes and results (`evals/`) and reports "
          "(`reports/`). Not an Obsidian vault.\n")
log = logging.getLogger("pv_memory.storage.system")


def read_probes(path: str | Path) -> dict[str, Any]:
    """A probe set, from a probes.yaml file or a system store that holds one at evals/probes.yaml."""
    location = Path(path)
    if location.is_dir():
        location = location / PROBES
    data = yaml.safe_load(location.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise TypeError(f"{location} does not hold a probe set")
    return data


def default_location() -> str:
    """PV_MEMORY_SYSTEM_STORE, else the example compose file's path."""
    return os.environ.get("PV_MEMORY_SYSTEM_STORE", DEFAULT_LOCATION)


class SystemStore:
    def __init__(self, root: str | Path, remote: str | None = None):
        self.root = Path(root)
        self.remote = remote

    @classmethod
    def from_settings(cls) -> SystemStore:
        return cls(default_location(), os.environ.get("PV_MEMORY_SYSTEM_REPO") or None)

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "-C", str(self.root), *args], check=check, capture_output=True, text=True)

    def ensure(self) -> bool:
        """Create the repo when it is missing, with its README. Returns whether it was created."""
        if (self.root / ".git").exists():
            return False
        self.root.mkdir(parents=True, exist_ok=True)
        self._git("init", "--quiet", "-b", "main")
        readme = self.root / "README.md"
        if not readme.exists():
            readme.write_text(README, encoding="utf-8")
        if self.remote:
            self._git("remote", "add", "origin", self.remote, check=False)
        return True

    def append(self, path: str, rows: Iterable[Mapping[str, Any]]) -> int:
        """Append rows to a JSONL file in the store, one compact JSON object per line."""
        lines = [json.dumps(dict(row), sort_keys=True, ensure_ascii=False, default=str) + "\n" for row in rows]
        if not lines:
            return 0
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as out:
            out.writelines(lines)
        return len(lines)

    def rows(self, path: str) -> list[dict[str, Any]]:
        target = self.root / path
        if not target.is_file():
            return []
        return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]

    def commit(self, message: str, trailers: Iterable[tuple[str, str]] = ()) -> str | None:
        """Commit everything written since the last commit, with the trailers; push when a backup remote is set.
        Returns the commit, or None when there was nothing to commit. A failed push is logged, never fatal: the
        commit stays local and goes with the next push."""
        self._git("add", "-A")
        if not self._git("status", "--porcelain").stdout.strip():
            return None
        body = message + ("\n\n" + "\n".join(f"{k}: {v}" for k, v in trailers) if trailers else "")
        self._git(*IDENTITY, "commit", "--quiet", "-m", body)
        commit = self._git("rev-parse", "HEAD").stdout.strip()
        if self.remote:
            pushed = self._git("push", "--quiet", "origin", "HEAD:main", check=False)
            if pushed.returncode:
                log.warning("could not push the system store to its backup remote; the commit stays local")
        return commit

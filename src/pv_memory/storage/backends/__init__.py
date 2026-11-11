"""Storage backends, one package per notes app. Core reaches them only through `open_store`."""
from __future__ import annotations

from pathlib import Path

from pv_memory.storage.port import Store

BACKENDS = ("obsidian-git",)


def open_store(kind: str, location: str | Path) -> Store:
    if kind == "obsidian-git":
        from pv_memory.storage.backends.obsidian_git import ObsidianGitStore

        return ObsidianGitStore(Path(location))
    raise ValueError(f"unknown storage backend {kind!r}; available: {', '.join(BACKENDS)}")

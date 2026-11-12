"""Storage backends, one package per notes app. Core reaches them only through `open_store`."""
from __future__ import annotations

import os
from pathlib import Path

from pv_memory.storage.port import Store

BACKENDS = ("obsidian-git",)
DEFAULT_BACKEND = "obsidian-git"


class UnknownBackend(ValueError):
    def __init__(self, kind: str):
        super().__init__(f"unknown storage backend {kind!r}; available: {', '.join(BACKENDS)}")
        self.kind = kind


def resolve_backend(kind: str | None = None) -> str:
    """The backend to use: the explicit kind, else PV_MEMORY_BACKEND, else the default."""
    return kind or os.environ.get("PV_MEMORY_BACKEND") or DEFAULT_BACKEND


def open_store(kind: str | None, location: str | Path) -> Store:
    kind = resolve_backend(kind)
    if kind == "obsidian-git":
        from pv_memory.storage.backends.obsidian_git import ObsidianGitStore

        return ObsidianGitStore(Path(location))
    raise UnknownBackend(kind)

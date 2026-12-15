# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Storage backends, one package per notes app. Core reaches them only through `open_store`."""
from __future__ import annotations

import os
from pathlib import Path

from pv_memory.storage.port import Store

BACKENDS = ("obsidian",)
DEFAULT_BACKEND = "obsidian"


class UnknownBackend(ValueError):
    def __init__(self, kind: str, message: str | None = None):
        super().__init__(message or f"unknown storage backend {kind!r}; available: {', '.join(BACKENDS)}")
        self.kind = kind


def resolve_backend(kind: str | None = None) -> str:
    """The backend to use: the explicit kind, else PV_MEMORY_BACKEND, else the default."""
    return kind or os.environ.get("PV_MEMORY_BACKEND") or DEFAULT_BACKEND


def _encryption_password(kind: str) -> str:
    """Encrypted mode's password, read from the file PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE names (a container secret)."""
    path = os.environ.get("PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE")
    password = Path(path).read_text(encoding="utf-8").rstrip("\r\n") if path else ""
    if not password:
        raise UnknownBackend(kind, "obsidian encrypted mode needs a password: set PV_MEMORY_OBSIDIAN_ENCRYPTION_PASSWORD_FILE "
                                   "to a non-empty file, or use git mode for an unencrypted remote")
    return password


def open_store(kind: str | None, location: str | Path) -> Store:
    kind = resolve_backend(kind)
    if kind == "obsidian":
        from pv_memory.storage.backends.obsidian import DEFAULT_SYNC, SYNC_MODES, ObsidianStore

        sync = os.environ.get("PV_MEMORY_OBSIDIAN_SYNC") or DEFAULT_SYNC
        if sync not in SYNC_MODES:
            raise UnknownBackend(kind, f"unknown obsidian sync mode {sync!r} in PV_MEMORY_OBSIDIAN_SYNC; "
                                       f"available: {', '.join(SYNC_MODES)}")
        dashboards = os.environ.get("PV_MEMORY_OBSIDIAN_DASHBOARDS", "").strip()
        if dashboards not in ("", "install"):
            raise UnknownBackend(kind, f"unknown PV_MEMORY_OBSIDIAN_DASHBOARDS value {dashboards!r}; use install, "
                                       "or leave it unset to install none")
        return ObsidianStore(Path(location), sync, _encryption_password(kind) if sync == "encrypted" else None,
                             dashboards=dashboards == "install")
    raise UnknownBackend(kind)

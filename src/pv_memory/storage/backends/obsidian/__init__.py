"""obsidian backend: the reference implementation of the storage port.

Records are Markdown files with flat YAML frontmatter in an Obsidian vault folder. In files mode an
outside service syncs that folder; in git mode the server keeps it current with a Git remote; in
encrypted mode it does the same with a remote encrypted the way the Fit plugin encrypts it.
Bases dashboards live in `dashboards/` beside this module; installing them into a vault is optional.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from pv_memory.storage.backends.obsidian.codec import decode, first_yaml_block, parse_frontmatter
from pv_memory.storage.backends.obsidian.vault import EncryptedClone, FileWatch, GitClone, Vault
from pv_memory.storage.port import Arrival, ConfigMissing, Entry, record_type_of

DASHBOARDS = Path(__file__).parent / "dashboards"

SYNC_MODES = ("files", "git", "encrypted")
DEFAULT_SYNC = "files"

_SHARED: Mapping[str, str] = {
    "properties": "flat",
    "append": "emulated",
    "generated_regions": "fenced",
    "attachments": "linked",
    "views": "native",
    "residency": "self_hosted",
}
# The server pulls and pushes: a refused push is Git's atomic stale-base check.
_GIT: Mapping[str, str] = {**_SHARED, "history": "git", "change_feed": "diff", "proposals": "branch",
                           "purge": "rewrite", "writes": "conditional"}
# One fixed profile per sync mode, declared here and checked by the test suite.
PROFILES: Mapping[str, Mapping[str, str]] = {
    # An outside service syncs the folder: no history, no atomic write, deletions it may keep.
    "files": {**_SHARED, "history": "none", "change_feed": "poll", "proposals": "staged",
              "purge": "best_effort", "writes": "check_then_write"},
    "git": _GIT,
    # Encryption changes how the remote stores files, not what Git guarantees.
    "encrypted": _GIT,
}


class ObsidianStore:
    kind = "obsidian"

    def __init__(self, root: Path, sync: str = DEFAULT_SYNC, password: str | None = None):
        if sync == "encrypted" and not password:
            raise ValueError("encrypted mode needs a password")
        self.vault = Vault(root)
        self.sync = sync
        self.password = password
        self._files = FileWatch(self.vault)

    def _config_text(self, name: str) -> str:
        path = self.vault.root / "_system" / f"{name}.md"
        if not path.is_file():
            raise ConfigMissing(name, f"_system/{name}.md")
        return self.vault.read(path)

    def read_config(self, name: str) -> dict[str, Any]:
        return first_yaml_block(self._config_text(name))

    def stamp(self) -> int | None:
        fm, _ = parse_frontmatter(self._config_text("policies"))
        value = fm.get("pv_memory_schema")
        return value if isinstance(value, int) else None

    def capabilities(self) -> Mapping[str, str]:
        return PROFILES[self.sync]

    def entries(self) -> Iterator[Entry]:
        for path in self.vault.markdown_files():
            location = path.relative_to(self.vault.root).as_posix()
            try:
                yield Entry(location, decode(self.vault.read(path)))
            except (yaml.YAMLError, TypeError, UnicodeDecodeError) as e:
                yield Entry(location, None, f"frontmatter could not be read: {type(e).__name__}")

    def records(self, record_type: str) -> Iterator[dict[str, Any]]:
        for entry in self.entries():
            if entry.record is not None and record_type_of(entry.record) == record_type:
                yield entry.record

    def fetch(self) -> list[Arrival]:
        if self.sync == "encrypted" and self.password:
            return [Arrival(sha, float(ts)) for sha, ts in EncryptedClone(self.vault.root, self.password).pull()]
        if self.sync == "git":
            return [Arrival(sha, float(ts)) for sha, ts in GitClone(self.vault.root).pull()]
        return [Arrival(path, mtime) for path, mtime in self._files.scan()]


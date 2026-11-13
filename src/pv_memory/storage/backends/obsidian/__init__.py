"""obsidian backend: the reference implementation of the storage port.

Records are Markdown files with flat YAML frontmatter in an Obsidian vault folder. In files mode an
outside service syncs that folder; in git mode the server keeps it current with a Git remote; in
encrypted mode it does the same with a remote encrypted the way the Fit plugin encrypts it.
Bases dashboards live in `dashboards/` beside this module; installing them into a vault is optional.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from pv_memory.storage.backends.obsidian.codec import decode, first_yaml_block, parse_frontmatter
from pv_memory.storage.backends.obsidian.vault import EncryptedClone, FileWatch, GitClone, UnknownCommit, Vault
from pv_memory.storage.port import (
    Arrival,
    Change,
    Changes,
    ConfigMissing,
    CursorExpired,
    Entry,
    RecordNotFound,
    record_type_of,
)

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
            yield _entry(path.relative_to(self.vault.root).as_posix(), path.read_bytes())

    def get(self, record_id: str) -> tuple[dict[str, Any], str]:
        for entry in self.entries():
            if entry.record is not None and entry.record.get("id") == record_id and entry.revision:
                return entry.record, entry.revision
        raise RecordNotFound(record_id)

    def changes(self, since: str | None) -> Changes:
        if self.sync == "files":
            return self._file_changes(since)
        clone: GitClone | EncryptedClone = (
            EncryptedClone(self.vault.root, self.password) if self.sync == "encrypted" and self.password
            else GitClone(self.vault.root))
        head = clone.current() if isinstance(clone, EncryptedClone) else clone.checked_out()
        if since is None:
            return Changes([], head or "")
        if not since:
            raise CursorExpired("the cursor names no commit; read the store in full")
        try:
            diff = clone.diff(since)
        except UnknownCommit as e:
            raise CursorExpired(f"commit {since} is not in the clone; read the store in full") from e
        changes: list[Change] = []
        problems: list[Entry] = []
        configs: list[str] = []
        for status, location, old in diff:
            if status == "D":
                entry = _entry(location, old or b"")
                if entry.record is not None and isinstance(entry.record.get("id"), str):
                    changes.append(Change(entry.record["id"], None, None))
                continue
            entry = _entry(location, (self.vault.root / location).read_bytes())
            _collect(entry, changes, problems, configs)
        return Changes(changes, head or since, problems, configs)

    def _file_changes(self, since: str | None) -> Changes:
        """Files mode: the cursor is a snapshot of each note's modification time and record id."""
        before: dict[str, list[Any]] = {}
        if since is not None:
            try:
                before = json.loads(since)
            except ValueError as e:
                raise CursorExpired("the cursor is not a files-mode snapshot; read the store in full") from e
        now: dict[str, list[Any]] = {}
        changes: list[Change] = []
        problems: list[Entry] = []
        configs: list[str] = []
        for path in self.vault.markdown_files():
            location = path.relative_to(self.vault.root).as_posix()
            mtime = path.stat().st_mtime_ns
            previous = before.get(location)
            if since is not None and previous is not None and previous[0] == mtime:
                now[location] = previous
                continue
            entry = _entry(location, path.read_bytes())
            record_id = entry.record.get("id") if entry.record is not None else None
            now[location] = [mtime, record_id if isinstance(record_id, str) else None]
            if since is not None:
                _collect(entry, changes, problems, configs)
        for location, (_, record_id) in before.items():
            if location not in now and record_id:
                changes.append(Change(record_id, None, None))
        return Changes(changes, json.dumps(now, sort_keys=True, separators=(",", ":")), problems, configs)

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


def _entry(location: str, data: bytes) -> Entry:
    """Decode one note. Its revision is a hash of its bytes, the same in every sync mode."""
    revision = hashlib.sha256(data).hexdigest()[:20]
    try:
        return Entry(location, decode(data.decode("utf-8")), revision=revision)
    except (yaml.YAMLError, TypeError, UnicodeDecodeError) as e:
        return Entry(location, None, f"frontmatter could not be read: {type(e).__name__}", revision)


def _collect(entry: Entry, changes: list[Change], problems: list[Entry], configs: list[str]) -> None:
    if entry.record is None:
        problems.append(entry)
    elif entry.record.get("type") == "system-config" and isinstance(entry.record.get("config"), str):
        configs.append(entry.record["config"])
    elif isinstance(entry.record.get("id"), str) and entry.revision:
        changes.append(Change(entry.record["id"], entry.record, entry.revision))

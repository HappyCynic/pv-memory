# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""obsidian backend: the reference implementation of the storage port.

Records are Markdown files with flat YAML frontmatter in an Obsidian vault folder. In files mode an
outside service syncs that folder; in git mode the server keeps it current with a Git remote; in
encrypted mode it does the same with a remote encrypted the way the Fit plugin encrypts it.
Bases dashboards live in `dashboards/` beside this module; installing them into a vault is optional.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pv_memory.storage.backends.obsidian.codec import (
    SETTLED,
    append_entry,
    decode,
    decode_at,
    edit_fields,
    encode,
    file_path,
    first_yaml_block,
    parse_frontmatter,
    rewrite_config,
)
from pv_memory.storage.backends.obsidian.vault import EncryptedClone, FileWatch, GitClone, UnknownCommit, Vault
from pv_memory.storage.port import (
    Applied,
    Arrival,
    Change,
    Changes,
    Changeset,
    ConfigMissing,
    CursorExpired,
    Entry,
    RecordNotFound,
    check_machine_owned,
    record_id_of,
    record_type_of,
)

DASHBOARDS = Path(__file__).parent / "dashboards"
DASHBOARD_FOLDER = "_system/dashboards"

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

    def __init__(self, root: Path, sync: str = DEFAULT_SYNC, password: str | None = None, dashboards: bool = False):
        if sync == "encrypted" and not password:
            raise ValueError("encrypted mode needs a password")
        self.vault = Vault(root)
        self.sync = sync
        self.password = password
        self.dashboards = dashboards  # PV_MEMORY_OBSIDIAN_DASHBOARDS=install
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

    def missing_views(self) -> list[str]:
        if not self.dashboards:
            return []
        return [base.name for base in sorted(DASHBOARDS.glob("*.base"))
                if not (self.vault.root / DASHBOARD_FOLDER / base.name).exists()]

    def entries(self) -> Iterator[Entry]:
        for path in self.vault.markdown_files():
            yield _entry(path.relative_to(self.vault.root).as_posix(), path.read_bytes())

    def get(self, record_id: str) -> tuple[dict[str, Any], str]:
        for entry in self.entries():
            if entry.record is not None and record_id_of(entry.record) == record_id and entry.revision:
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
                if entry.record is not None and (record_id := record_id_of(entry.record)):
                    changes.append(Change(record_id, None, None))
                continue
            entry = _entry(location, (self.vault.root / location).read_bytes())
            _collect(entry, changes, problems, configs)
        return Changes(_moves_kept(changes), head or since, problems, configs)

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
            now[location] = [mtime, record_id_of(entry.record) if entry.record is not None else None]
            if since is not None:
                _collect(entry, changes, problems, configs)
        for location, (_, record_id) in before.items():
            if location not in now and record_id:
                changes.append(Change(record_id, None, None))
        return Changes(_moves_kept(changes), json.dumps(now, sort_keys=True, separators=(",", ":")), problems, configs)

    def apply(self, changeset: Changeset) -> Applied:
        current = {rid: entry for entry in self.entries()
                   if entry.record is not None and (rid := record_id_of(entry.record))}
        for edit in changeset.edits:
            if (found := current.get(edit.record_id)) is not None and found.record is not None:
                check_machine_owned(found.record, edit)
        stale = [e.record_id for e in changeset.edits
                 if (found := current.get(e.record_id)) is None or found.revision != e.base_rev]
        for create in changeset.creates:
            rid = record_id_of(create.record)
            if rid in current and current[rid].record != decode(encode(dict(create.record))):
                stale.append(str(rid))
        if stale and self.capabilities()["writes"] == "conditional":
            return Applied({}, tuple(stale))
        self._before_write()
        expected: dict[str, tuple[str, bytes]] = {}  # record id -> (vault path, the bytes written)
        removed: list[str] = []  # vault paths a note moved away from
        self._originals: dict[str, bytes | None] = {}  # vault path -> its bytes before this changeset
        for create in changeset.creates:
            rid = str(record_id_of(create.record))
            if rid in stale or rid in current:  # already there, as written: a replayed flush
                continue
            path = file_path(dict(create.record), encrypted=self.sync == "encrypted")
            if create.record.get("type") == "inbox_note" and create.record.get("ingested") is True:
                path = settled_location(path, datetime.now(UTC).year)  # drafted and settled before one flush
            if (self.vault.root / path).exists():
                stale.append(rid)
                continue
            expected[rid] = (path, self._write(path, encode(dict(create.record))))
        for edit in changeset.edits:
            if edit.record_id in stale:
                continue
            entry = current[edit.record_id]
            text = (self.vault.root / entry.location).read_text(encoding="utf-8")
            record_type = record_type_of(entry.record or {})
            fields = dict(edit.fields)
            location = entry.location
            if record_type == "inbox_note":  # pin the id the moment pv-memory first touches the note
                fields["id"] = edit.record_id
                if fields.get("ingested") is True and not location.startswith(SETTLED):
                    # settled: out of the inbox, into the archive, keeping its pinned id and so its lineage
                    location = settled_location(location, datetime.now(UTC).year)
                    if (self.vault.root / location).exists():
                        location = f"{location[:-3]}-{edit.record_id}.md"
                    removed.append(entry.location)
            expected[edit.record_id] = (location, self._write(location, edit_fields(text, record_type, fields)))
        for append in changeset.appends:
            path = file_path(dict(append.log), encrypted=False)
            target = self.vault.root / path
            text = target.read_text(encoding="utf-8") if target.is_file() else encode(
                {k: v for k, v in append.log.items() if k not in ("body", "sections")})
            key = str(append.entry.get("block_id") or append.entry.get("op_id"))
            expected[key] = (path, self._write(path, append_entry(text, dict(append.entry), str(append.log.get("type")))))
        for config in changeset.configs:
            path = f"_system/{config.name}.md"
            text = self._config_text(config.name)
            expected[f"config:{config.name}"] = (path, self._write(path, rewrite_config(text, dict(config.data))))
        if changeset.views:  # only files still missing now: a dashboard the user holds, edited or not, stays theirs
            for name in self.missing_views():
                path = f"{DASHBOARD_FOLDER}/{name}"
                expected[f"view:{name}"] = (path, self._write(path, (DASHBOARDS / name).read_text(encoding="utf-8")))
        for path in removed:
            self._remove(path)
        lost = tuple(rid for rid, (path, data) in expected.items()
                     if not (self.vault.root / path).is_file() or (self.vault.root / path).read_bytes() != data)
        commit, moved = self._after_write(changeset, [path for path, _ in expected.values()], removed) if expected \
            else (None, [])
        if moved:  # the remote changed these files after the check: nothing from this changeset was pushed
            if self.sync == "encrypted":  # git mode's reset already put the working tree back
                self._restore()
            return Applied({}, tuple(stale) + tuple(rid for rid, (path, _) in expected.items() if path in moved))
        revisions = {rid: _entry(path, data).revision or "" for rid, (path, data) in expected.items() if rid not in lost}
        return Applied(revisions, tuple(stale), lost, commit)

    def _write(self, path: str, text: str) -> bytes:
        """Write one file atomically, so a reader never sees half of it."""
        data = text.encode("utf-8")
        target = self.vault.root / path
        self._originals.setdefault(path, target.read_bytes() if target.is_file() else None)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".pv-memory-tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        return data

    def _remove(self, path: str) -> None:
        target = self.vault.root / path
        self._originals.setdefault(path, target.read_bytes() if target.is_file() else None)
        target.unlink(missing_ok=True)

    def _restore(self) -> None:
        """Put back every file this changeset wrote, as it was before (removing the ones it created)."""
        for path, data in self._originals.items():
            target = self.vault.root / path
            if data is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(data)

    def _before_write(self) -> None:
        """Git modes bring the server's copy up to date before writing, so the commit lands on the remote's head."""
        if self.sync != "files":
            self.fetch()

    def _after_write(self, changeset: Changeset, paths: list[str],
                     removed: list[str] | None = None) -> tuple[str | None, list[str]]:
        """Git modes commit what was written as one commit with the changeset's message and trailers, and push it;
        files mode leaves it to the outside sync service. Returns (the commit, paths the remote changed meanwhile)."""
        if self.sync == "files":
            return None, []
        message = changeset.message or "pv-memory: changeset"
        if changeset.trailers:
            message += "\n\n" + "\n".join(f"{key}: {value}" for key, value in changeset.trailers)
        if self.sync == "encrypted" and self.password:
            data = {path: (self.vault.root / path).read_bytes() for path in paths}
            return EncryptedClone(self.vault.root, self.password).commit_and_push(data, message, removed or [])
        return GitClone(self.vault.root).commit_and_push([*paths, *(removed or [])], message)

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
        return Entry(location, decode_at(location, data.decode("utf-8")), revision=revision)
    except (yaml.YAMLError, TypeError, UnicodeDecodeError) as e:
        return Entry(location, None, f"frontmatter could not be read: {type(e).__name__}", revision)


def _moves_kept(changes: list[Change]) -> list[Change]:
    """A note moved within the store shows up as a deletion at its old path and an arrival at its new one, in
    either order. It still exists, so drop the deletion."""
    present = {c.record_id for c in changes if not c.deleted}
    return [c for c in changes if not (c.deleted and c.record_id in present)]


def settled_location(location: str, year: int) -> str:
    """Where a settled inbox note moves: `_inbox/_settled/<year>/`, keeping its file name."""
    return f"{SETTLED}{year}/{location.rsplit('/', 1)[-1]}"


def _collect(entry: Entry, changes: list[Change], problems: list[Entry], configs: list[str]) -> None:
    if entry.record is None:
        problems.append(entry)
    elif entry.record.get("type") == "system-config" and isinstance(entry.record.get("config"), str):
        configs.append(entry.record["config"])
    elif (record_id := record_id_of(entry.record)) and entry.revision:
        changes.append(Change(record_id, entry.record, entry.revision))

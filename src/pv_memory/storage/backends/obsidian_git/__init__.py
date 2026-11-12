"""obsidian-git backend: the reference implementation of the storage port.

Records are Markdown files with flat YAML frontmatter in Git repos. Bases dashboards for this
backend live in `dashboards/` beside this module; installing them into a vault is optional.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

from pv_memory.storage.backends.obsidian_git.codec import decode, first_yaml_block, parse_frontmatter
from pv_memory.storage.backends.obsidian_git.vault import GitClone, Vault
from pv_memory.storage.port import Arrival, ConfigMissing, Entry, record_type_of

DASHBOARDS = Path(__file__).parent / "dashboards"

PROFILE: Mapping[str, str] = {
    "history": "git",
    "properties": "flat",
    "append": "emulated",
    "change_feed": "diff",
    "proposals": "branch",
    "purge": "rewrite",
    "generated_regions": "fenced",
    "attachments": "linked",
    "views": "native",
    "residency": "self_hosted",
    "writes": "conditional",
}


class ObsidianGitStore:
    kind = "obsidian-git"

    def __init__(self, root: Path):
        self.vault = Vault(root)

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
        return PROFILE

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
        return [Arrival(sha, float(ts)) for sha, ts in GitClone(self.vault.root).fetch()]


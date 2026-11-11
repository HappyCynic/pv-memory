"""obsidian-git backend: the reference implementation of the storage port.

Records are Markdown files with flat YAML frontmatter in Git repos. Bases dashboards for this
backend live in `dashboards/` beside this module.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pv_memory.storage.backends.obsidian_git.codec import decode, first_yaml_block
from pv_memory.storage.vault import Vault

DASHBOARDS = Path(__file__).parent / "dashboards"


class ObsidianGitStore:
    kind = "obsidian-git"

    def __init__(self, root: Path):
        self.vault = Vault(root)

    def read_config(self, name: str) -> dict[str, Any]:
        path = self.vault.root / "_system" / f"{name}.md"
        return first_yaml_block(self.vault.read(path)) if path.exists() else {}

    def records(self, record_type: str) -> Iterator[dict[str, Any]]:
        for path in self.vault.markdown_files():
            record = decode(self.vault.read(path))
            if record.get("type") == record_type:
                yield record

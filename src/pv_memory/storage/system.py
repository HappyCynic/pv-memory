"""Storage: files in the system store (mem-system). Phase 1 reads the eval probe set; the system store module that
writes the journal, ledger and reports arrives with the write path (Phase 2).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

PROBES = Path("evals") / "probes.yaml"


def read_probes(path: str | Path) -> dict[str, Any]:
    """A probe set, from a probes.yaml file or a system store that holds one at evals/probes.yaml."""
    location = Path(path)
    if location.is_dir():
        location = location / PROBES
    data = yaml.safe_load(location.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise TypeError(f"{location} does not hold a probe set")
    return data

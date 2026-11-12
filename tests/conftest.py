"""Shared fixtures: a disposable copy of the mem-core template and synthetic claims."""
import shutil
from pathlib import Path

import pytest

TEMPLATE = Path("vault-templates/mem-core")
CLAIM_ID = "clm-01JB7Q4V2N8K"
CLAIM_FIELDS = {
    "id": CLAIM_ID,
    "type": "semantic",
    "subject": "'[[jane-doe]]'",
    "predicate": "works_at",
    "cardinality": "one",
    "value": "Acme Corp",
    "statement": "Jane works at Acme Corp",
    "attribution": "user-stated",
    "user_quote": "Jane just started at Acme last week",
    "trust": "first-party",
    "valid_from": "2026-10-14",
    "recorded_at": "2026-10-21T14:05:00-05:00",
    "sensitivity": "personal",
}


def claim_text(body: str = "Jane works at Acme Corp.\n", **fields: str | None) -> str:
    merged = {**CLAIM_FIELDS, **fields}
    lines = [f"{k}: {v}" for k, v in merged.items() if v is not None]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "mem-core"
    shutil.copytree(TEMPLATE, root)
    return root


@pytest.fixture
def write_claim(vault: Path):
    def write(name: str = "jane-doe--works_at--4V2N8K.md", body: str = "Jane works at Acme Corp.\n", **fields: str | None) -> Path:
        path = vault / "10-semantic" / "claims" / name
        path.write_text(claim_text(body, **fields), encoding="utf-8")
        return path

    return write

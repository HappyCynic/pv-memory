"""Canonical record rules. Format-neutral: native formats are parsed by each backend's codec."""
from __future__ import annotations

from typing import Any

SUPPORTED_SCHEMAS = frozenset({1})


def nested_keys(record: dict[str, Any], record_type: str) -> list[str]:
    """Keys holding nested mappings. Canonical records are flat so every backend can hold them;
    procedural records keep Agent Skills' `metadata` mapping."""
    allowed = {"metadata"} if record_type == "procedural" else set()
    return [k for k, v in record.items() if isinstance(v, dict) and k not in allowed]


def schema_supported(version: int) -> bool:
    return version in SUPPORTED_SCHEMAS

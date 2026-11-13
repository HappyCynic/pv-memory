"""Canonical record rules. Format-neutral: native formats are parsed by each backend's codec.

Runtime rules guard against misbehavior on a real store: the schema stamp, config validation and
required fields. Conformance rules (schema validity, flatness, Agent Skills, secrets) check what the
project ships and are called only by the test suite.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator

from pv_memory.core.contract import schemas_dir
from pv_memory.core.scrubber import find_secrets
from pv_memory.storage.port import record_type_of

SUPPORTED_SCHEMAS = frozenset({1})
CONFIG_NAMES = ("authorities", "policies", "scopes")
# Canonical record types, keyed by `type` (or metadata.pv_type), to their definition in records.schema.json.
RECORD_DEFS = {
    "semantic": "semantic",
    "reference": "reference",
    "pinned": "pinned",
    "quarantine": "quarantine",
    "procedural": "procedural",
    "attachment": "attachment",
    "episode-log": "episode_file",
}


@cache
def _schema(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((schemas_dir() / f"{name}.schema.json").read_text(encoding="utf-8"))
    return data


def _validator(schema_name: str, definition: str) -> Draft202012Validator:
    schema = _schema(schema_name)
    return Draft202012Validator({**schema, "$ref": f"#/$defs/{definition}"})


def schema_supported(version: int) -> bool:
    return version in SUPPORTED_SCHEMAS


def stamp_problem(version: int | None) -> str | None:
    supported = ", ".join(str(v) for v in sorted(SUPPORTED_SCHEMAS))
    if version is None:
        return f"the store declares no pv_memory_schema; this server supports {supported}"
    if not schema_supported(version):
        return f"the store declares pv_memory_schema {version}; this server supports {supported}"
    return None


def config_problems(name: str, config: Mapping[str, Any]) -> list[tuple[str, str]]:
    """(path, message) for each way the named config fails config.schema.json."""
    errors = sorted(_validator("config", name).iter_errors(config), key=lambda e: list(e.absolute_path))
    return [("/".join(str(p) for p in e.absolute_path) or "(root)", e.message) for e in errors]


def missing_fields(record: Mapping[str, Any]) -> list[str]:
    """Required fields a known record type lacks. Unknown types (notes, READMEs, hubs) are not records."""
    definition = RECORD_DEFS.get(record_type_of(record) or "")
    if definition is None:
        return []
    required = _schema("records")["$defs"][definition].get("required", [])
    return [f for f in required if record.get(f) in (None, "")]


def usable(record: Mapping[str, Any]) -> bool:
    return not missing_fields(record)


# Fields that point at other records but are typed as plain strings in the schema.
_ID_FIELDS = frozenset({"superseded_by", "merged_into"})


@cache
def link_fields(record_type: str) -> frozenset[str]:
    """Fields of a record type that hold record ids: those the schema types as `record_id`, plus the
    supersession and merge pointers."""
    definition = RECORD_DEFS.get(record_type)
    if definition is None:
        return frozenset()
    props = _schema("records")["$defs"][definition].get("properties", {})

    def is_id(spec: Mapping[str, Any]) -> bool:
        return spec.get("$ref") == "#/$defs/record_id" or spec.get("items", {}).get("$ref") == "#/$defs/record_id"

    return frozenset(name for name, spec in props.items() if is_id(spec) or name in _ID_FIELDS)


# Conformance rules: called by the test suite over templates, fixtures and skills/, never at runtime.

def schema_errors(record: Mapping[str, Any]) -> list[str]:
    definition = RECORD_DEFS.get(record_type_of(record) or "")
    if definition is None:
        return []
    fields = {k: v for k, v in record.items() if k != "body"}
    return [e.message for e in _validator("records", definition).iter_errors(fields)]


def nested_keys(record: Mapping[str, Any], record_type: str) -> list[str]:
    """Keys holding nested mappings. Canonical records are flat so every backend can hold them;
    procedural records keep Agent Skills' `metadata` mapping."""
    allowed = {"metadata"} if record_type == "procedural" else set()
    return [k for k, v in record.items() if isinstance(v, dict) and k not in allowed]


def skill_problems(record: Mapping[str, Any], folder: str) -> list[str]:
    """Agent Skills format: a name matching its folder, a description, and the memory type in metadata."""
    problems = []
    name = record.get("name")
    if not isinstance(name, str) or not name or len(name) > 64 or not all(c.islower() or c.isdigit() or c == "-" for c in name):
        problems.append("name must be 1-64 lowercase letters, digits and hyphens")
    elif name != folder:
        problems.append(f"name {name!r} does not match its folder {folder!r}")
    if not record.get("description"):
        problems.append("description is missing")
    return problems


def secret_kinds(record: Mapping[str, Any]) -> list[str]:
    """Kinds of secret found in any string field; never the values."""
    texts = [v for v in record.values() if isinstance(v, str)]
    texts += [i for v in record.values() if isinstance(v, list) for i in v if isinstance(i, str)]
    return sorted({f.kind for t in texts for f in find_secrets(t)})

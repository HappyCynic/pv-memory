# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Canonical record rules. Format-neutral: native formats are parsed by each backend's codec.

Runtime rules guard against misbehavior on a real store: the schema stamp, config validation and
required fields. Conformance rules (schema validity, flatness, Agent Skills, secrets) check what the
project ships and are called only by the test suite.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, date, datetime
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator

from pv_memory.core import labels as label_list
from pv_memory.core.contract import schemas_dir
from pv_memory.core.scrubber import find_secrets
from pv_memory.core.types import MEMORY_TYPE_OF_RECORD, MemoryType
from pv_memory.storage.port import record_type_of

SUPPORTED_SCHEMAS = frozenset({1})
CONFIG_NAMES = ("authorities", "policies", "scopes")
# Canonical record types, keyed by `type` (or metadata.pv_type), to their definition in records.schema.json.
RECORD_DEFS = {
    "semantic": "semantic",
    "reference": "reference",
    "pinned": "pinned",
    "pin_request": "pin_request",
    "quarantine": "quarantine",
    "procedural": "procedural",
    "attachment": "attachment",
    "episode-log": "episode_file",
    "inbox_note": "inbox_note",
    "entity": "entity",
    "alias_proposal": "alias_proposal",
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
    found = [("/".join(str(p) for p in e.absolute_path) or "(root)", e.message) for e in errors]
    if name == "scopes" and not found:  # labels a valid scopes config uses must be ones it defines
        found += label_list.problems(config)
    return found


def config_key_problem(key: str) -> tuple[str, str] | None:
    """(path, message) when a configuration key names a setting config.schema.json does not define, so a change to
    it would be accepted and then never read. Free-form maps (clients, labels, domains) take any name."""
    defs = _schema("config")["$defs"]
    parts = [p for p in key.split("/") if p]
    if not parts or parts[0] not in defs or parts[0] == "server":
        return key or "(empty)", "not a configuration; the configurations are scopes, authorities, policies"
    node: Any = defs[parts[0]]
    for i, part in enumerate(parts[1:], start=1):
        while isinstance(node, dict) and "$ref" in node:
            node = defs[node["$ref"].rsplit("/", 1)[-1]]
        if not isinstance(node, dict) or node.get("type") not in (None, "object"):
            return None  # inside a value (a list or a scalar): left to schema validation
        properties = node.get("properties") or {}
        if part in properties:
            node = properties[part]
            continue
        pattern = next((v for p, v in (node.get("patternProperties") or {}).items() if re.search(p, part)), None)
        extra = node.get("additionalProperties")
        if pattern is not None or isinstance(extra, dict):
            node = pattern if pattern is not None else extra
            continue
        if extra is True or not properties:
            return None
        here = "/".join(parts[:i])
        return "/".join(parts[: i + 1]), f"not a setting; {here} holds {', '.join(sorted(properties))}"
    return None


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


# Per-type rules for the seven memory types (design: Typed memory model).

def memory_type_of(record: Mapping[str, Any]) -> MemoryType | None:
    """The memory type a stored record belongs to, or None for items that are not memory (notes, config,
    attachments). Working memory is never stored, so no record maps to it."""
    return MEMORY_TYPE_OF_RECORD.get(record_type_of(record) or "")


def sensitivity_of(record: Mapping[str, Any], labels: label_list.Labels | None = None) -> str:
    """A record's label: its own, else the deployment's default. It may be one the list does not define, which
    makes the record unusable; check with `labels.defines`."""
    return (labels or label_list.from_scopes(None)).of(record)


def as_date(value: Any) -> date | None:
    """A date field as a date, whether the codec gave a date, a datetime or an ISO string."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def as_datetime(value: Any) -> datetime | None:
    """A timestamp field as an aware datetime (UTC when it carries no zone); a bare date is its midnight."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        moment = datetime(value.year, value.month, value.day)
    elif isinstance(value, str) and value:
        try:
            moment = datetime.fromisoformat(value.replace(" ", "T", 1) if len(value) > 10 else value)
        except ValueError:
            return None
    else:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def created_at(record: Mapping[str, Any]) -> datetime | None:
    """When a record came into memory: the first use in its activation history."""
    meta = record.get("metadata")
    candidates = [record.get("recorded_at"), record.get("pinned_at"), record.get("date"),
                  meta.get("approved_at") if isinstance(meta, Mapping) else None, record.get("gist_fetched_at")]
    return next((moment for c in candidates if (moment := as_datetime(c)) is not None), None)


def statement_of(record: Mapping[str, Any]) -> str:
    """The one line recall shows for a record."""
    kind = memory_type_of(record)
    if kind is MemoryType.REFERENCE:
        label, gist = record.get("label") or "", record.get("gist") or ""
        return f"{label}: {gist}" if gist else str(label)
    if kind is MemoryType.PROCEDURAL:
        return f"{record.get('name')}: {record.get('description')}"
    return str(record.get("statement") or "")


def type_policy(policies: Mapping[str, Any], kind: MemoryType) -> tuple[float | None, float | None]:
    """(decay d, threshold tau) for a memory type from the policies config. None means the type does not decay
    (pinned, reference) or has no threshold."""
    entry = (policies.get("types") or {}).get(kind.value) or {}
    d, tau = entry.get("decay_d"), entry.get("tau")
    return (float(d) if d is not None else None, float(tau) if tau is not None else None)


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


# Agent Skills names: groups of lowercase letters and digits joined by single hyphens (agentskills.io/specification).
_SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def skill_problems(record: Mapping[str, Any], folder: str) -> list[str]:
    """Agent Skills format: a name matching its folder, a description, and the memory type in metadata."""
    problems = []
    name = record.get("name")
    if not isinstance(name, str) or len(name) > 64 or not _SKILL_NAME.fullmatch(name):
        problems.append("name must be 1-64 lowercase letters and digits joined by single hyphens, with no hyphen "
                        "at either end")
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

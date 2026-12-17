# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Obsidian codec: canonical records to and from Markdown with flat YAML frontmatter.

The only place Obsidian's native format is parsed. Core sees canonical fields and record ids.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

import yaml

CLAIM_NAME = re.compile(r"^[a-z0-9-]+--[a-z][a-z0-9_]*--[0-9A-Za-z]{6}\.md$")
WIKILINK = re.compile(r"^\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]$")
SECTION = re.compile(r"^## (\d{1,2}:\d{2})\s*·\s*(.*?)\s*$")
FIELD = re.compile(r"^- (\w+):\s*(.*?)\s*$")
BLOCK_ID = re.compile(r"\s*\^(ep-[0-9a-z]+)\s*$")
# How each list field of an episode entry is joined on one line.
_SEPARATORS = {"quotes": " · ", "decisions": "; ", "conditions": "; ", "corrections": "; ", "claims": ", ",
               "attachments": ", "}
FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.DOTALL | re.MULTILINE)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split a Markdown record into (frontmatter, body). The body is everything after the closing line."""
    m = FRONTMATTER.match(text)
    if not m:
        return {}, text
    data = yaml.safe_load(m.group(1)) or {}
    if not isinstance(data, dict):
        raise TypeError("frontmatter must be a mapping")
    return data, text[m.end():]


def first_yaml_block(text: str) -> dict[str, Any]:
    """Return the first fenced yaml block in a Markdown file (used for _system config)."""
    m = re.search(r"```yaml\n(.*?)```", text, re.DOTALL)
    return (yaml.safe_load(m.group(1)) or {}) if m else {}


def link_to_id(value: Any) -> Any:
    """Canonical link fields hold record ids; Obsidian stores them as wikilinks, possibly aliased."""
    if isinstance(value, str) and (m := WIKILINK.match(value.strip())):
        return m.group(1).strip()
    if isinstance(value, list):
        return [link_to_id(v) for v in value]
    return value


def decode(text: str) -> dict[str, Any]:
    """Markdown record to canonical record: frontmatter fields plus `body`, every wikilink as an id."""
    fm, body = parse_frontmatter(text)
    record = {k: link_to_id(v) for k, v in fm.items()}
    record["body"] = body
    if record.get("type") == "episode-log":
        record["sections"] = episode_sections(body)
    return record


INBOX = "_inbox/"
SETTLED = INBOX + "_settled/"  # where settled inbox notes are archived, by year


def inbox_id(location: str) -> str:
    """An inbox note's id: stable while the note keeps its path in the store."""
    return "inb-" + hashlib.sha256(location.encode("utf-8")).hexdigest()[:16]


PINNED_INBOX_ID = re.compile(r"^inb-[0-9a-f]{16}$")
ENTITIES = "10-semantic/entities/"
# Fields an entity hub's location gives it, so they are never written into the user's note.
_ENTITY_DERIVED = frozenset({"type", "id", "kind"})


def decode_at(location: str, text: str) -> dict[str, Any]:
    """Decode a note found at `location`. A note in `_inbox/` (not its README, not a typed record) is an inbox
    note: its text is the body, and its frontmatter may hold `sensitivity`, `drafted_by`, `about`, `source_kind`,
    `ingested` and a pinned `id`. Without a pinned id, the id is derived from the note's location. A note under
    `10-semantic/entities/` without another type is an entity hub: its id is its file name and its kind its folder."""
    record = decode(text)
    if location.startswith(INBOX) and location.endswith(".md") and location.rsplit("/", 1)[-1] != "README.md" \
            and record.get("type") in (None, "inbox_note"):
        record["type"] = "inbox_note"
        if not PINNED_INBOX_ID.match(str(record.get("id") or "")):
            record["id"] = inbox_id(location)
    name = location.rsplit("/", 1)[-1]
    if location.startswith(ENTITIES) and name.endswith(".md") and name != "README.md" \
            and record.get("type") in (None, "entity"):
        # An entity hub: its id is its slug and its kind its folder; the user owns everything else.
        folders = location[len(ENTITIES):].split("/")[:-1]
        record.update(type="entity", id=name[:-3])
        if folders:
            record["kind"] = folders[0]
        if not isinstance(record.get("aliases"), list):
            record["aliases"] = [record["aliases"]] if isinstance(record.get("aliases"), str) else []
        record.setdefault("name", name[:-3])
    return record


def episode_sections(body: str) -> list[dict[str, Any]]:
    """Episode entries: one `## HH:MM · topic` section each, with `- field: value` lines and the block id
    on the summary line."""
    sections: list[dict[str, Any]] = []
    for line in body.splitlines():
        if m := SECTION.match(line):
            sections.append({"time": m.group(1), "topic": m.group(2)})
        elif sections and (f := FIELD.match(line)):
            name, value = f.group(1), f.group(2)
            if name == "summary" and (b := BLOCK_ID.search(value)):
                sections[-1]["block_id"] = b.group(1)
                value = value[: b.start()]
            if name in _SEPARATORS:
                sections[-1][name] = [v.strip().strip("“”\"") for v in value.split(_SEPARATORS[name]) if v.strip()]
            else:
                sections[-1][name] = value
    return sections


def claim_name_problem(filename: str, record_id: str | None, encrypted: bool = False) -> str | None:
    """Conformance check for claim file names; the runtime identifies records by `id`, never by name. In encrypted
    mode a file pv-memory created is named by its record id alone."""
    if encrypted and record_id and filename == f"{record_id}.md":
        return None
    if not CLAIM_NAME.match(filename):
        return f"{filename} is not named <subject-slug>--<predicate>--<6-char id>.md"
    suffix = filename[:-3].rsplit("--", 1)[1]
    if not record_id or not record_id.endswith(suffix):
        return f"{filename} ends in {suffix}, which does not match id {record_id!r}"
    return None


# Encoding: canonical records to Markdown, the inverse of decode.

# Fields written as wikilinks, per record type: those whose ids name a note in the vault (an entity hub).
LINK_FIELDS = {"semantic": frozenset({"subject"})}
# Fields that are not frontmatter: the body follows it, and an episode log's sections live in its body.
_NOT_FRONTMATTER = frozenset({"body", "sections"})
# Where each record type's files live, and the episode log's path pattern.
# A domain name that is safe as a folder name; any other domain's references are filed by id alone.
_SLUG = re.compile(r"[a-z0-9][a-z0-9_-]*")
FOLDERS = {"semantic": "10-semantic/claims", "quarantine": "50-quarantine", "pin_request": "00-pinned/_requests",
           "pinned": "00-pinned", "reference": "30-references", "attachment": "40-attachments",
           "inbox_note": "_inbox", "entity": "10-semantic/entities", "alias_proposal": "10-semantic/_aliases"}


def _field_lines(name: str, value: Any) -> str:
    """One frontmatter field as YAML: scalars and nested mappings in block style, lists of scalars inline."""
    if isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value):
        flow = yaml.safe_dump(value, default_flow_style=True, allow_unicode=True, width=1 << 20).strip()
        return f"{name}: {flow}\n"
    return yaml.safe_dump({name: value}, default_flow_style=False, allow_unicode=True, sort_keys=False, width=1 << 20)


def _as_link(record_type: str | None, name: str, value: Any) -> Any:
    if name in LINK_FIELDS.get(record_type or "", frozenset()) and isinstance(value, str) and value:
        return f"[[{value}]]"
    return value


def encode(record: dict[str, Any]) -> str:
    """Canonical record to Markdown: flat frontmatter in the record's own field order, link fields as wikilinks,
    then the body. An episode log's sections are written into its body."""
    record_type = record.get("type") if isinstance(record.get("type"), str) else None
    # An inbox note is recognised by where it lives, so a drafted one looks like any note the user writes there.
    skip = _NOT_FRONTMATTER | ({"type"} if record_type == "inbox_note" else
                              _ENTITY_DERIVED if record_type == "entity" else frozenset())
    lines = "".join(_field_lines(k, _as_link(record_type, k, v)) for k, v in record.items()
                    if k not in skip and v is not None)
    body = str(record.get("body") or "")
    if record_type == "episode-log" and not body and record.get("sections"):
        body = "".join(entry_text(s) for s in record["sections"])
    return f"---\n{lines}---\n{body}"


def entry_text(entry: dict[str, Any]) -> str:
    """One episode entry as its `## HH:MM · topic` section, the block id on the summary line."""
    out = [f"## {entry['time']} · {entry.get('topic') or ''}".rstrip()]
    out.append(f"- summary: {entry['summary']} ^{entry['block_id']}")
    for name, sep in _SEPARATORS.items():
        values = entry.get(name)
        if values:
            shown = [f"“{v}”" for v in values] if name == "quotes" else [str(v) for v in values]
            out.append(f"- {name}: {sep.join(shown)}")
    return "\n".join(out) + "\n"


def activity_line(entry: dict[str, Any]) -> str:
    """Lines of the day's activity record, one per operation: time, client, operation, record id and what it
    says. An entry is one operation, or a flush's operations under `lines`."""
    if isinstance(entry.get("lines"), list):
        return "".join(activity_line(line) for line in entry["lines"])
    parts = [entry.get("time"), entry.get("client"), entry.get("kind"), entry.get("record_id"), entry.get("statement")]
    return "- " + " · ".join(str(p) for p in parts if p) + "\n"


def append_entry(text: str, entry: dict[str, Any], log_type: str = "episode-log") -> str:
    """A log with one more entry at its end; everything before it is kept byte for byte. An episode log gets a
    section; the activity record gets a line."""
    if text and not text.endswith("\n"):
        text += "\n"
    if log_type == "activity":
        return text + activity_line(entry)
    separator = "\n" if text and not text.endswith("---\n") else ""
    return text + separator + entry_text(entry)


def _top_level(line: str) -> bool:
    return bool(line) and not line[0].isspace() and not line.startswith("- ") and not line.startswith("#")


def edit_fields(text: str, record_type: str | None, fields: dict[str, Any]) -> str:
    """Set or remove frontmatter fields in place. Every other line, and the body, stays byte for byte.
    A dotted name (`metadata.status`) is a field of a nested mapping, indented under its parent."""
    m = FRONTMATTER.match(text)
    if not m:  # a note the user wrote without frontmatter (an inbox note): give it some, body untouched
        text = "---\n---\n" + text
        m = FRONTMATTER.match(text)
        assert m is not None
    head = text[: m.start(1)]
    lines = m.group(1).splitlines(keepends=True)
    tail = text[m.end(1):]
    for name, value in fields.items():
        parent, _, child = name.partition(".")
        if child:
            lines = _edit_nested(lines, parent, child, value)
        else:
            lines = _edit_top(lines, name, None if value is None else _field_lines(name, _as_link(record_type, name, value)))
    return head + "".join(lines) + tail


def _span(lines: list[str], start: int, indent: int) -> int:
    """The index after a field's value: continuation lines are indented deeper, or list items under it."""
    end = start + 1
    while end < len(lines):
        line = lines[end]
        stripped = line.lstrip(" ")
        depth = len(line) - len(stripped)
        if line.strip() == "" or depth > indent or (depth == indent and stripped.startswith("- ")):
            end += 1
            continue
        break
    return end


def _edit_top(lines: list[str], name: str, new: str | None) -> list[str]:
    for i, line in enumerate(lines):
        if _top_level(line) and line.split(":", 1)[0] == name:
            end = _span(lines, i, 0)
            return lines[:i] + ([new] if new else []) + lines[end:]
    if new is None:
        return lines
    if lines and not lines[-1].endswith("\n"):
        lines = [*lines[:-1], lines[-1] + "\n"]
    return [*lines, new]


def _edit_nested(lines: list[str], parent: str, child: str, value: Any) -> list[str]:
    for i, line in enumerate(lines):
        if _top_level(line) and line.split(":", 1)[0] == parent:
            end = _span(lines, i, 0)
            block = lines[i + 1:end]
            indent = next((len(b) - len(b.lstrip(" ")) for b in block if b.strip()), 2)
            new = None if value is None else " " * indent + _field_lines(child, value)
            for j, inner in enumerate(block):
                if len(inner) - len(inner.lstrip(" ")) == indent and inner.strip().split(":", 1)[0] == child:
                    stop = j + 1 + (_span(block, j, indent) - j - 1)
                    block = block[:j] + ([new] if new else []) + block[stop:]
                    return lines[:i + 1] + block + lines[end:]
            return lines[:i + 1] + block + ([new] if new else []) + lines[end:]
    if value is None:
        return lines
    return [*lines, _field_lines(parent, {child: value})]


def file_path(record: dict[str, Any], encrypted: bool = False) -> str:
    """Where a new record's file goes, relative to the vault. Claims are named
    `<subject-slug>--<predicate>--<6-char id>.md`, except in encrypted mode, where every file pv-memory creates is
    named by its record id alone, because Fit leaves file names recoverable. Episode logs are
    `YYYY/MM/YYYY-MM-DD--<client>.md`."""
    record_type = record.get("type")
    if record_type == "activity":
        return f"_system/activity/{record['date']}.md"
    if record_type == "episode-log":
        day = str(record["date"])
        return f"{day[:4]}/{day[5:7]}/{day}--{record['client']}.md"
    if record_type == "procedural" or (record.get("metadata") or {}).get("pv_type") == "procedural":
        return f"20-procedural/_proposals/{record['name']}/SKILL.md"
    folder = FOLDERS.get(str(record_type))
    if folder is None:
        raise ValueError(f"no folder for record type {record_type!r}")
    record_id = str(record["id"])
    if record_type == "reference" and not encrypted and _SLUG.fullmatch(str(record.get("domain") or "")):
        return f"{folder}/{record['domain']}/{record_id}.md"
    if record_type == "semantic" and not encrypted:
        return f"{folder}/{record['subject']}--{record['predicate']}--{record_id[-6:]}.md"
    return f"{folder}/{record_id}.md"


# Config files: the fenced yaml block of a `_system/` note, rewritten in place with comments kept.

_YAML_BLOCK = re.compile(r"(```yaml\n)(.*?)(```)", re.DOTALL)


def _merge(node: Any, value: Any) -> Any:
    """`value`, applied onto a round-trip node so its comments, order and quoting survive where content is unchanged."""
    from ruamel.yaml.comments import CommentedMap, CommentedSeq

    if isinstance(node, CommentedMap) and isinstance(value, dict):
        for key in [k for k in node if k not in value]:
            del node[key]
        for key, item in value.items():
            node[key] = _merge(node[key], item) if key in node else _styled(item)
        return node
    if isinstance(node, CommentedSeq) and isinstance(value, list):
        if list(node) == value:
            return node
        node.clear()
        node.extend(value)
        return node
    if node == value:
        return node
    return _styled(value)


def _styled(value: Any) -> Any:
    """A new value in the templates' style: lists of plain values inline (`[a, b]`), mappings in block style."""
    from ruamel.yaml.comments import CommentedMap, CommentedSeq

    if isinstance(value, dict):
        out = CommentedMap()
        for key, item in value.items():
            out[key] = _styled(item)
        return out
    if isinstance(value, list):
        seq = CommentedSeq([_styled(v) for v in value])
        if all(not isinstance(v, (dict, list)) for v in value):
            seq.fa.set_flow_style()
        return seq
    return value


def rewrite_config(text: str, data: dict[str, Any]) -> str:
    """A `_system/` config note with its first yaml block set to `data`. Everything outside the block, and the
    comments, key order and quoting of values that did not change, stays as it was."""
    import io

    from ruamel.yaml import YAML

    m = _YAML_BLOCK.search(text)
    if not m:
        raise ValueError("the config note has no ```yaml block to rewrite")
    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 1 << 20
    rt.indent(mapping=2, sequence=4, offset=2)
    node = rt.load(m.group(2)) or {}
    node = _merge(node, data)
    out = io.StringIO()
    rt.dump(node, out)
    return text[:m.start(2)] + out.getvalue() + text[m.end(2):]

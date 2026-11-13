"""Obsidian codec: canonical records to and from Markdown with flat YAML frontmatter.

The only place Obsidian's native format is parsed. Core sees canonical fields and record ids.
"""
from __future__ import annotations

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


def claim_name_problem(filename: str, record_id: str | None) -> str | None:
    """Conformance check for claim file names; the runtime identifies records by `id`, never by name."""
    if not CLAIM_NAME.match(filename):
        return f"{filename} is not named <subject-slug>--<predicate>--<6-char id>.md"
    suffix = filename[:-3].rsplit("--", 1)[1]
    if not record_id or not record_id.endswith(suffix):
        return f"{filename} ends in {suffix}, which does not match id {record_id!r}"
    return None

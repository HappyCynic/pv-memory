"""Obsidian codec: canonical records to and from Markdown with flat YAML frontmatter.

The only place Obsidian's native format is parsed. Core sees canonical fields and record ids.
"""
from __future__ import annotations

import re
from typing import Any

import yaml

CLAIM_NAME = re.compile(r"^[a-z0-9-]+--[a-z][a-z0-9_]*--[0-9A-Za-z]{6}\.md$")
WIKILINK = re.compile(r"^\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]$")


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split a Markdown record into (frontmatter, body)."""
    if not text.startswith("---"):
        return {}, text
    _, fm, body = text.split("---", 2)
    data = yaml.safe_load(fm) or {}
    if not isinstance(data, dict):
        raise TypeError("frontmatter must be a mapping")
    return data, body.lstrip("\n")


def first_yaml_block(text: str) -> dict[str, Any]:
    """Return the first fenced yaml block in a Markdown file (used for _system config)."""
    m = re.search(r"```yaml\n(.*?)```", text, re.DOTALL)
    return (yaml.safe_load(m.group(1)) or {}) if m else {}


def link_to_id(value: Any) -> Any:
    """Canonical link fields hold record ids; Obsidian stores them as wikilinks."""
    if isinstance(value, str) and (m := WIKILINK.match(value.strip())):
        return m.group(1).strip()
    return value


def decode(text: str) -> dict[str, Any]:
    """Markdown record to canonical record: frontmatter fields plus `body`, links as ids."""
    fm, body = parse_frontmatter(text)
    record = {k: link_to_id(v) if k == "subject" else v for k, v in fm.items()}
    record["body"] = body
    return record

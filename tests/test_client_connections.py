# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The client guide (docs/clients.md): what a user needs to connect each client, with nothing deployment-specific."""
import re
from pathlib import Path

GUIDE = Path("docs/clients.md")
PLACEHOLDER_HOSTS = {"memory.example.com", "127.0.0.1"}
DOC_HOSTS = {"claude.com", "code.claude.com", "support.claude.com"}  # vendors' own documentation


def _section(name: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index(f"## {name}\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def test_client_connections__claude_connection_guide__guide_covers_claude():
    claude = _section("Claude")
    for needed in ("custom connector", "Authorization: Bearer", "client name", "memory://instructions/claude",
                   "onboarding"):
        assert needed in claude, needed


def test_client_connections__claude_connection_guide__nothing_deployment_specific():
    text = GUIDE.read_text(encoding="utf-8")
    hosts = set(re.findall(r"https?://([^/:\s)]+)", text))
    assert hosts and hosts <= PLACEHOLDER_HOSTS | DOC_HOSTS, hosts - PLACEHOLDER_HOSTS - DOC_HOSTS
    assert not re.search(r"\b[A-Za-z0-9_-]{32,}\b", text)  # nothing shaped like a real token

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Client identity and scopes (ADR-001, ADR-020): a client names itself, its bearer token must allow that name, and
the server enforces every client's write scope alike."""
import asyncio
import json
import re
from pathlib import Path

import pytest

from pv_memory.adapters import mcp_server
from pv_memory.core import identity
from pv_memory.core.recall import Refused

SCOPES = {"clients": {
    "claude": {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"], "verdicts": True},
    "muse": {"write_mode": "quarantine", "may_write": ["quarantine"], "read_labels": ["general"], "verdicts": False},
    "gemini": {"write_mode": "direct", "may_write": ["semantic"], "read_labels": ["general"], "verdicts": False},
}}


@pytest.fixture
def served(vault: Path, tmp_path: Path, monkeypatch):
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setenv("PV_MEMORY_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mcp_server, "_memory", None)
    return vault


def call(name: str, **arguments) -> dict:
    result = asyncio.run(mcp_server.mcp.call_tool(name, arguments))
    return json.loads(result.content[0].text)


def test_scopes__claimed_client_allowed_by_the_token__allowed_client_acts_as_itself(served, bearer):
    bearer("shared-token", ["claude", "chatgpt"])
    ctx = call("memory_context", client="chatgpt")
    assert "handle" in ctx
    stored = call("memory_remember", client="chatgpt", client_ref="r1", claims=[{
        "statement": "Jane works at Acme Corp", "subject": "jane-doe", "predicate": "works_at", "value": "Acme Corp",
        "source_kind": "user_stated", "user_quote": "Jane started at Acme", "sensitivity": "personal"}],
        handle=ctx["handle"])
    record = mcp_server.memory().index.get(mcp_server.memory().store, stored["items"][0]["id"]).item.record
    assert record["source_client"] == "chatgpt"


def test_scopes__claimed_client_allowed_by_the_token__client_outside_the_token_refused(served, bearer):
    bearer("laptop-token", ["claude-code"])
    refused = call("memory_context", client="claude")
    assert refused["rule"] == "token_allows_client" and refused["allowed"] == ["claude-code"]
    assert "claude" in refused["message"]
    assert refused["instruction"] == ("This connection's client name is claude-code. Call again with client "
                                      "claude-code.")
    stored = call("memory_remember", client="claude", client_ref="r1", claims=[{
        "statement": "x", "subject": "jane-doe", "predicate": "likes", "value": "x", "source_kind": "user_stated",
        "user_quote": "x"}])
    assert stored["rule"] == "token_allows_client"
    assert mcp_server.memory().wal.ops() == []  # nothing written


def test_scopes__claimed_client_allowed_by_the_token__several_names_refusal_asks_user(served, bearer):
    bearer("shared-token", ["claude", "chatgpt"])
    refused = call("memory_context", client="claude-code")
    assert refused["rule"] == "token_allows_client" and refused["allowed"] == ["chatgpt", "claude"]
    assert "ask the user which of these names" in refused["instruction"].lower()
    assert "chatgpt, claude" in refused["instruction"] and "do not guess" in refused["instruction"].lower()


def test_scopes__claimed_client_allowed_by_the_token__one_token_per_client_or_one_shared(served, bearer):
    bearer("gw-claude", ["claude"])
    bearer("gw-chatgpt", ["chatgpt"])
    bearer("shared", ["claude", "chatgpt", "gemini"])
    for token, client in (("gw-claude", "claude"), ("gw-chatgpt", "chatgpt"), ("shared", "claude"),
                          ("shared", "chatgpt"), ("shared", "gemini")):
        bearer.use(token)
        assert "handle" in call("memory_context", client=client), (token, client)
    bearer.use("gw-chatgpt")
    assert call("memory_context", client="claude")["rule"] == "token_allows_client"


def test_scopes__claimed_client_allowed_by_the_token__no_token_fails_closed(served, bearer):
    bearer("shared", ["claude"])
    bearer.use(None)  # a call that reached the tool without any token (outside the HTTP path)
    refused = call("memory_context", client="claude")
    assert refused["rule"] == "token_allows_client" and refused["allowed"] == []
    with pytest.raises(Refused):
        identity.resolve(claimed="claude", allowed=None)


def test_scopes__handles_follow_the_token__borrowed_handle_refused(served, bearer):
    bearer("claude-token", ["claude"])
    bearer("muse-token", ["muse"])
    handle = call("memory_context", client="claude")["handle"]
    assert "abstained" in call("memory_recall", query="Where does Jane work?", handle=handle)
    bearer.use("muse-token")
    assert call("memory_recall", query="Where does Jane work?", handle=handle)["rule"] == "token_allows_client"


def test_scopes__write_scope__unknown_client_refused():
    with pytest.raises(Refused) as e:
        identity.scope_of(SCOPES, "copilot")
    r = e.value.refusal.to_dict()
    assert r["rule"] == "scope_allows" and set(r["allowed"]) == {"claude", "muse", "gemini"}


def test_records__config_validation__credential_ref_refused(vault):
    from pv_memory.core.preflight import StoreRefused, open_checked

    scopes = vault / "_system/scopes.md"
    scopes.write_text(re.sub(r"^  claude:\n", "  claude:\n    credential_ref: PV_MEMORY_TOKEN_CLAUDE\n",
                             scopes.read_text(), count=1, flags=re.MULTILINE))
    with pytest.raises(StoreRefused) as e:
        open_checked(None, vault)
    (finding,) = e.value.findings
    assert finding.rule == "config_invalid" and finding.location.endswith("clients/claude/credential_ref")

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Onboarding (add-onboarding): the generated prompt and the pending status."""
import asyncio
import re

import pytest
from conftest import memory_for

from pv_memory.core import configuration, onboarding, recall, verdicts
from pv_memory.storage.backends import open_store
from pv_memory.storage.wal import Wal

HOSTISH = re.compile(r"https?://|\b\w+\.(?:com|net|org|io|local|lan)\b")


@pytest.fixture
def mem(vault):
    memory = memory_for(vault)
    memory.wal = Wal()
    return memory


def approve_kids(memory):
    filed = configuration.propose(memory, client="claude", handle="h", user_quote="Add kids",
                                  change=[{"op": "add", "key": "scopes/labels/kids", "value": "About the children."}])
    item = next(i for i in recall.review(memory, client="claude", limit=10)["items"] if i["id"] == filed["id"])
    verdicts.verdict(memory, client="claude", item_id=item["id"], rev=item["rev"], verdict="approve", handle="h")


def test_onboarding__onboarding_prompt__prompt_generated_from_configuration(mem):
    text = onboarding.prompt(mem, "claude")
    for client in ("claude", "claude-code", "chatgpt", "gemini", "muse"):
        assert f"- {client}:" in text
    for label in ("general", "personal", "family", "health", "finance", "work"):
        assert f"- {label}:" in text
    assert "- email: pim-server" in text and "- pantry: inventory-server" in text
    assert "memory_configure" in text and "memory_review" in text and "Never infer approval" in text
    for topic in onboarding.TOPICS:
        assert topic in text
    assert not HOSTISH.search(text), HOSTISH.search(text)


def test_onboarding__onboarding_prompt__prompt_follows_the_configuration(mem):
    assert "- kids:" not in onboarding.prompt(mem, "claude")
    approve_kids(mem)
    assert "- kids: About the children." in onboarding.prompt(mem, "claude")


def test_onboarding__onboarding_prompt__prompt_refused_to_low_trust_clients(mem):
    text = onboarding.prompt(mem, "muse")
    assert "muse may not" in text and "claude" in text and "memory_configure" not in text


def test_onboarding__onboarding_prompt__built_in_memory_asked_per_client(mem):
    text = onboarding.prompt(mem, "claude")
    assert re.search(r"- claude: .*built-in memory: allowed", text)
    assert re.search(r"- chatgpt: .*built-in memory: keep_out", text)
    assert "built-in memory" in onboarding.TOPICS[2] and "restrictions" in onboarding.TOPICS[1]
    assert "bearer token" in text  # adding a client also needs a token listing it (ADR-020)


def test_onboarding__onboarding_prompt__served_with_the_callers_token(vault, tmp_path, monkeypatch, bearer):
    from pv_memory.adapters import mcp_server

    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setenv("PV_MEMORY_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mcp_server, "_memory", None)
    bearer("t", ["claude"])
    result = asyncio.run(mcp_server.mcp.get_prompt("onboarding", {"client": "claude"}))
    assert "memory_configure" in result.messages[0].content.text
    bearer("other", ["muse"])
    bearer.use("other")  # a token that does not allow claude
    refused = asyncio.run(mcp_server.mcp.get_prompt("onboarding", {"client": "claude"}))
    assert "does not allow the client 'claude'" in refused.messages[0].content.text


def test_records__shipped_content__onboarding_marker_matches_the_template():
    store = open_store(None, "vault-templates/mem-core")
    configs = {name: store.read_config(name) for name in ("scopes", "authorities", "policies")}
    assert configs["scopes"]["onboarding_template_rev"] == onboarding.template_rev(configs), (
        "the template's configs changed: set onboarding_template_rev in _system/scopes.md to "
        f"{onboarding.template_rev(configs)}")


def test_onboarding__onboarding_status__fresh_deployment_flagged(mem):
    ctx = recall.context(mem, client="claude").to_dict()
    assert ctx["onboarding"] == "pending"
    assert "onboarding_guide" in ctx["onboarding_hint"] and "'claude'" in ctx["onboarding_hint"]
    assert "not about remembering facts" in ctx["onboarding_hint"] and "bearer token" in ctx["onboarding_hint"]
    assert "onboarding" not in recall.context(mem, client="muse").to_dict()  # may not configure


def test_onboarding__onboarding_status__configured_deployment_not_flagged(mem):
    approve_kids(mem)
    assert "onboarding" not in recall.context(mem, client="claude").to_dict()
    assert "onboarding_template_rev" not in mem.config("scopes")


def test_onboarding__onboarding_status__hand_edit_ends_onboarding(mem):
    scopes = mem.config("scopes")
    scopes["clients"]["gemini"]["read_labels"] = ["general"]
    mem.index.put_config(mem.store, "scopes", scopes)
    assert "onboarding" not in recall.context(mem, client="claude").to_dict()


def test_onboarding__onboarding_prompt__guide_in_memory_config(mem):
    """Found in the live test (2026-12-11): agents in some clients cannot fetch MCP prompts, so memory_config carries
    the same guide, and onboarding can be run again after the template's configuration has changed."""
    approve_kids(mem)
    guide = configuration.describe(mem, "claude")["onboarding_guide"]
    assert guide == onboarding.prompt(mem, "claude") and "- kids: About the children." in guide


def test_onboarding__onboarding_prompt__account_instructions_listed(mem):
    from pv_memory.core.instructions import for_memory

    text = onboarding.prompt(mem, "claude")
    assert "account-level instructions" in onboarding.TOPICS[-1]
    assert f"- claude: memory://instructions/claude, revision {for_memory(mem, 'claude').rev}" in text
    before = for_memory(mem, "claude").rev
    approve_kids(mem)  # live config changes the generated instructions only if they depend on it
    assert "- kids:" in onboarding.prompt(mem, "claude") and for_memory(mem, "claude").rev == before

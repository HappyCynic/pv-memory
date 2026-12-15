# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""The MCP server: settings, the handle rule and results passed through from core, called in process."""
import asyncio
import json
from pathlib import Path

import pytest
from conftest import claim_text, note_text

from pv_memory.adapters import mcp_server


@pytest.fixture
def served(vault: Path, tmp_path: Path, monkeypatch, bearer):
    """The server's memory opened from settings, over a files-mode copy of the template vault."""
    monkeypatch.delenv("PV_MEMORY_OBSIDIAN_SYNC", raising=False)
    monkeypatch.setenv("PV_MEMORY_CORE_STORE", str(vault))
    monkeypatch.setenv("PV_MEMORY_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(mcp_server, "_memory", None)
    bearer()  # a token allowing every template client, as a deployment's gateway would send
    return vault


def call(name: str, **arguments) -> dict:
    result = asyncio.run(mcp_server.mcp.call_tool(name, arguments))
    assert not result.is_error, result
    return json.loads(result.content[0].text)


def handle(client: str = "claude") -> str:
    return call("memory_context", client=client)["handle"]


def test_core_architecture__server_configuration__stores_from_settings(served, tmp_path):
    (served / "10-semantic" / "claims" / "jane.md").write_text(claim_text(), encoding="utf-8")
    result = call("memory_recall", query="Where does Jane work?", handle=handle())
    assert [i["statement"] for i in result["items"]] == ["Jane works at Acme Corp"]
    assert (tmp_path / "data" / "index.sqlite").exists() and (tmp_path / "data" / "journal.sqlite").exists()


def test_tool_contract__handle_for_scoped_reads__recall_without_handle_refused(served):
    missing = call("memory_recall", query="Where does Jane work?")
    unknown = call("memory_recall", query="Where does Jane work?", handle="ctx-not-from-this-server")
    assert (missing["rule"], unknown["rule"]) == ("handle_required", "unknown_handle")
    assert all("memory_context" in r["allowed"] and r["refused"] for r in (missing, unknown))
    for tool, args in {"memory_search": {"query": "Jane"}, "memory_get": {"id": "clm-01JB7Q4V2N8K"},
                       "memory_why": {"id": "clm-01JB7Q4V2N8K"}, "memory_review": {}}.items():
        assert call(tool, **args)["rule"] == "handle_required", tool
    assert "abstained" in call("memory_recall", query="Where does Jane work?", handle=handle())


def test_tool_contract__exhaustive_search__finds_what_recall_left_out(served):
    for i in range(12):
        (served / "10-semantic" / "claims" / f"hobby{i:02d}.md").write_text(claim_text(
            f"Jane likes hobby number {i}.\n", id=f"clm-01JB00HOBY{i:02d}", predicate="likes", cardinality="many",
            value=f"hobby {i}", statement=f"Jane likes hobby number {i}", sensitivity="general"), encoding="utf-8")
    ctx = handle()
    recalled = call("memory_recall", query="Which hobby does Jane like?", budget_tokens=200, handle=ctx)
    searched = call("memory_search", query="Which hobby does Jane like?", handle=ctx)
    assert recalled["left_out"] > 0 and "memory_search" in recalled["overflow_hint"]
    ids = [i["id"] for i in searched["items"]]
    assert {i["id"] for i in recalled["items"]} <= set(ids)
    assert len(ids) == len(recalled["items"]) + recalled["left_out"]


def test_tool_contract__recall_results__optional_fields_pass_through(served):
    statement = "Jane likes hobby number 99, " + "with a long account of every club meeting she went to, " * 40
    (served / "10-semantic" / "claims" / "big.md").write_text(claim_text(
        f"{statement}\n", id="clm-01JB00HOBYBIG", predicate="likes", cardinality="many", value="hobby 99",
        statement=statement), encoding="utf-8")
    (served / "00-pinned" / "pin-01JB00000001.md").write_text(note_text({
        "id": "pin-01JB00000001", "type": "pinned", "statement": "Never book flights before 10 am",
        "user_quote": "Never book flights before 9 am", "pinned_at": "2026-01-01", "approved_by": "user",
        "approved_rev": "0123456789abcdef", "sensitivity": "general"}), encoding="utf-8")
    context = call("memory_context", client="claude")
    result = call("memory_recall", query="Which hobby does Jane like?", budget_tokens=200, handle=context["handle"])
    assert result["items"] == [] and result["abstained"] is False and result["left_out"] == 1
    assert "overflow_hint" in result
    (pin,) = context["pinned"]
    assert pin["approval"] == "lapsed"


def test_core_architecture__agent_readable_refusals__write_tools_refused_through_the_server(served):
    refusal = call("memory_forget", target="clm-01JB7Q4V2N8K", mode="suppress")
    assert refusal["rule"] == "phase_not_enabled" and "Phase 3" in refusal["message"]
    assert "memory_recall" in refusal["allowed"]
    stored = call("memory_remember", client="claude", client_ref="r1", claims=[{
        "statement": "Jane works at Acme Corp", "subject": "jane-doe", "predicate": "works_at", "value": "Acme Corp",
        "source_kind": "user_stated", "user_quote": "Jane started at Acme"}])
    assert stored["items"][0]["status"] == "pending_commit"


def _resource(uri: str) -> dict:
    (contents,) = asyncio.run(mcp_server.mcp.read_resource(uri))
    return json.loads(contents.content)


def test_instructions__revision_and_surfaces__resource_matches_cli(served, capsys):
    from pv_memory.adapters.cli import main

    resource = _resource("memory://instructions/claude")
    assert main(["instructions", str(served), "--client", "claude"]) == 0
    out, err = capsys.readouterr()
    assert resource["text"] == out.rstrip("\n") and f"rev {resource['rev']} " in err
    assert resource["fits"] and resource["client"] == "claude"


def test_instructions__revision_and_surfaces__resource_served_after_tools(served):
    """The resource is read on the server's own thread, after tools have opened the index there."""
    call("memory_context", client="claude")
    assert _resource("memory://instructions/claude")["client"] == "claude"


def test_instructions__revision_and_surfaces__over_budget_fails_cli(served, capsys):
    from pv_memory.adapters.cli import main

    scopes = served / "_system" / "scopes.md"
    text = scopes.read_text(encoding="utf-8")
    scopes.write_text(text.replace("    verdicts: true\n", "    verdicts: true\n    instructions_max_chars: 200\n", 1),
                      encoding="utf-8")
    assert main(["instructions", str(served), "--client", "claude"]) == 1
    out, err = capsys.readouterr()
    assert "Memory protocol" in out and f"{len(out.rstrip(chr(10)))}/200 chars" in err


def test_tool_contract__inbox_review_items__inbox_note_in_review(served):
    from pv_memory.core.contract import load_contract

    (served / "_inbox" / "tea.md").write_text("Jane Doe prefers tea\n", encoding="utf-8")
    review = {t["name"]: t for t in load_contract("v1")["tools"]}["memory_review"]
    assert "inbox" in review["inputSchema"]["properties"]["kinds"]["items"]["enum"]
    (item,) = call("memory_review", kinds=["inbox"], limit=10, handle=handle())["items"]
    assert item["kind"] == "inbox" and item["statement"] == "Jane Doe prefers tea" and item["rev"]
    assert item["id"].startswith("inb-") and item["verdicts"] == ["approve", "reject", "skip"]

# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

import asyncio
import json
from pathlib import Path

from pv_memory.adapters.mcp_server import mcp
from pv_memory.core.contract import load_contract

EXPECTED = {
    "memory_context", "memory_recall", "memory_search", "memory_get", "memory_remember", "memory_draft_note",
    "memory_log_episode", "memory_feedback",
    "memory_supersede", "memory_forget", "memory_checkpoint", "memory_why", "memory_review", "memory_verdict",
    "memory_config", "memory_configure",
}
READ_ONLY = {"memory_context", "memory_recall", "memory_search", "memory_get", "memory_why", "memory_review",
             "memory_config"}


def test_tool_contract__complete_v1__contract_shape():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    assert set(tools) == EXPECTED
    for name, t in tools.items():
        assert t["annotations"]["readOnlyHint"] is (name in READ_ONLY)
        assert t["description"] and t["inputSchema"]["type"] == "object"
    assert tools["memory_forget"]["annotations"]["destructiveHint"] is True
    served = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(served) == EXPECTED  # the server registers exactly the contract's tools, with the same inputs
    for name, t in tools.items():
        # clients see the contract's schema exactly, constraints and descriptions included
        assert served[name].input_schema == t["inputSchema"], name
        assert served[name].title == t["title"] and served[name].description == t["description"], name
        # and the function behind it takes exactly the contract's fields, requiring the same ones
        params = mcp._tool_manager.get_tool(name).fn_metadata.arg_model.model_json_schema()
        assert set(params["properties"]) == set(t["inputSchema"]["properties"]), name
        assert set(params.get("required", [])) == set(t["inputSchema"].get("required", [])), name


def test_tool_contract__additive_only__required_field_added_fails():
    snapshot = {t["name"]: t for t in json.loads(Path("tests/snapshots/tools.v1.snapshot.json").read_text())["tools"]}
    current = {t["name"]: t for t in load_contract("v1")["tools"]}
    for name, old in snapshot.items():
        assert name in current, f"{name} removed from v1"
        new = current[name]["inputSchema"]
        missing = set(old["inputSchema"]["properties"]) - set(new["properties"])
        assert not missing, f"{name} lost fields {missing}"
        added_required = set(new.get("required", [])) - set(old["inputSchema"].get("required", []))
        assert not added_required, f"{name} made fields required: {added_required}"


BACKEND_IDENTIFIERS = {"path", "file", "page_id", "block_id"}


def _properties(schema: dict, where: str):
    """Every (location, name, schema) property in a JSON Schema, nested ones included."""
    for name, prop in (schema.get("properties") or {}).items():
        yield f"{where}.{name}", name, prop
        yield from _properties(prop, f"{where}.{name}")
        if isinstance(prop.get("items"), dict):
            yield from _properties(prop["items"], f"{where}.{name}[]")


def test_tool_contract__backend_neutral_surface__no_backend_identifiers():
    client_names = []
    for name, tool in _tools().items():
        for where, prop_name, prop in _properties(tool["inputSchema"], name):
            assert prop_name not in BACKEND_IDENTIFIERS, where
            if prop_name == "sensitivity":  # labels are the deployment's, never a fixed list
                assert "enum" not in prop and prop["pattern"] == "^[a-z0-9][a-z0-9-]{0,63}$", where
            if prop_name == "client":
                client_names.append((where, prop))
            elif prop_name == "suppress_for":
                client_names.append((where, prop["items"]))
    assert {w.split(".")[0] for w, _ in client_names} >= {"memory_context", "memory_remember", "memory_forget"}
    for where, prop in client_names:  # any configured client name, never a fixed list
        assert "enum" not in prop and prop["pattern"] == "^[a-z0-9][a-z0-9-]{0,63}$", where


def test_tool_contract__server_instructions__instructions_present():
    instructions = load_contract("v1")["instructions"]
    assert "system of record" in instructions and "user_quote" in instructions


def _tools() -> dict:
    return {t["name"]: t for t in load_contract("v1")["tools"]}


def test_tool_contract__handle_for_scoped_reads__review_takes_a_handle():
    tools = _tools()
    for name in ("memory_get", "memory_review"):
        assert "handle" in tools[name]["inputSchema"]["properties"]
        assert "handle" not in tools[name]["inputSchema"].get("required", [])


def test_tool_contract__handle_for_scoped_reads__feedback_and_verdict_take_a_handle():
    tools = _tools()
    for name in ("memory_feedback", "memory_verdict"):
        assert "handle" in tools[name]["inputSchema"]["properties"]
        assert "handle" not in tools[name]["inputSchema"].get("required", [])


def test_tool_contract__exhaustive_search__search_tool_described():
    search = _tools()["memory_search"]
    assert search["annotations"]["readOnlyHint"] is True
    assert set(search["inputSchema"]["properties"]) == {"query", "types", "handle"}
    assert "slow" in search["description"] and "overflow_hint" in search["description"]


def test_tool_contract__recall_results__descriptions_explain_fields():
    tools = _tools()
    recall_desc, context_desc = tools["memory_recall"]["description"], tools["memory_context"]["description"]
    assert "overflow_hint" in recall_desc and "memory_search" in recall_desc
    assert "approval: lapsed" in recall_desc and "approval: lapsed" in context_desc



def test_tool_contract__draft_note_tool__tool_in_the_contract():
    tools = {t["name"]: t for t in load_contract("v1")["tools"]}
    draft = tools["memory_draft_note"]
    assert set(draft["inputSchema"]["required"]) == {"client", "client_ref", "body", "source_kind"}
    assert set(draft["inputSchema"]["properties"]) == {"client", "client_ref", "handle", "body", "source_kind",
                                                       "about", "sensitivity", "references"}
    assert "held until the user approves the note" in draft["description"]
    assert "not the user's" in draft["description"]
    assert draft["annotations"]["readOnlyHint"] is False


def test_tool_contract__supersede_statement_input__contract_accepts_the_statement():
    from jsonschema import Draft202012Validator

    tool = {t["name"]: t for t in load_contract("v1")["tools"]}["memory_supersede"]
    schema = Draft202012Validator(tool["inputSchema"])
    base = {"old_id": "clm-0123456789", "value": "Acme Corp", "user_quote": "Jane moved to Acme"}
    assert schema.is_valid({**base, "statement": "Jane Doe works at Acme Corp."})
    assert not schema.is_valid({**base, "statement": ""})
    assert "statement" not in tool["inputSchema"]["required"]
